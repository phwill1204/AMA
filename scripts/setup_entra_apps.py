"""Create or update the Entra objects that the treasury services need. The script is idempotent and safe to re-run.

It creates:
- the Control API app (v2 tokens), with roles Treasury.Viewer, Treasury.Approver and Treasury.Agent and the delegated scope access_as_user;
- the Execution app, with the application roles Treasury.Execute and Treasury.Confirmations.Read (audience of the
  execution APIM and the bank/TMS simulator);
- the treasurer portal SPA, pre-authorised for access_as_user so users see no consent prompt;
- the SQL admin group sg-treasury-sql-admins-pov (members: the signed-in user and, once it exists, the migrator identity).

It assigns:
- the signed-in user: Treasury.Viewer and Treasury.Approver;
- id-treasury-agents-pov-swc: Treasury.Agent;
- id-treasury-execution-adapter-pov-swc: Treasury.Execute;
- id-treasury-reconciliation-pov-swc: Treasury.Confirmations.Read.

Re-run it after infra/apps.bicep has created id-treasury-migrator-pov-swc, so the migrator joins the SQL admin group.
Usage: python scripts/setup_entra_apps.py [--portal-redirect-uri URL]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import uuid

import httpx
from azure.identity import AzureCliCredential

GRAPH = "https://graph.microsoft.com/v1.0"
ARM = "https://management.azure.com"
NS = uuid.UUID("5f0c8a4e-6c1b-4f3e-9f57-3a1d2b7c9e10")  # Fixed namespace, so role and scope IDs stay stable across runs.

API_APP = "app-treasury-control-api-pov"
EXEC_APP = "app-treasury-execution-pov"
SPA_APP = "app-treasury-portal-pov"
SQL_GROUP = "sg-treasury-sql-admins-pov"
IDENTITY_RG = "rg-treasury-security-pov-swc"
DEFAULT_REDIRECT = "https://apim-treasury-agent-dev-pov-swc.azure-api.net/portal/"

API_ROLES = [
    ("Treasury.Viewer", "Treasury viewer", "Read Gold products, proposals and the ledger.", ["User"]),
    ("Treasury.Approver", "Treasury approver", "Approve or reject agent proposals (human only).", ["User"]),
    ("Treasury.Agent", "Treasury agent", "Read allow-listed Gold products for an agent run.", ["Application"]),
]
EXEC_ROLES = [
    ("Treasury.Execute", "Treasury execute", "Submit approved, validated instructions through the execution APIM.",
     ["Application"]),
    ("Treasury.Confirmations.Read", "Treasury confirmations reader",
     "Read bank/TMS confirmations through the execution APIM (reconciliation only).", ["Application"]),
]


def stable_id(name: str) -> str:
    return str(uuid.uuid5(NS, name))


class Client:
    def __init__(self) -> None:
        self.credential = AzureCliCredential()
        self.http = httpx.Client(timeout=60)

    def _headers(self, scope: str) -> dict:
        return {"Authorization": f"Bearer {self.credential.get_token(scope).token}", "Content-Type": "application/json"}

    def graph(self, method: str, path: str, body: dict | None = None) -> dict:
        for attempt in range(6):
            response = self.http.request(method, f"{GRAPH}{path}", json=body,
                                         headers=self._headers("https://graph.microsoft.com/.default"))
            # New objects take a few seconds to replicate across Graph.
            if response.status_code in (400, 404) and attempt < 5 and "does not exist" in response.text:
                time.sleep(5)
                continue
            if response.status_code >= 400:
                raise RuntimeError(f"{method} {path} -> {response.status_code}: {response.text}")
            return response.json() if response.content else {}
        return {}

    def arm(self, path: str) -> dict | None:
        response = self.http.get(f"{ARM}{path}", headers=self._headers("https://management.azure.com/.default"))
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()


def find_one(client: Client, collection: str, odata_filter: str) -> dict | None:
    items = client.graph("GET", f"/{collection}?$filter={odata_filter}").get("value", [])
    return items[0] if items else None


def app_roles(roles: list) -> list[dict]:
    return [{"id": stable_id(value), "value": value, "displayName": name, "description": description,
             "allowedMemberTypes": members, "isEnabled": True} for value, name, description, members in roles]


def ensure_app(client: Client, name: str, body: dict) -> dict:
    app = find_one(client, "applications", f"displayName eq '{name}'")
    if app is None:
        app = client.graph("POST", "/applications", {"displayName": name, "signInAudience": "AzureADMyOrg", **body})
        print(f"created app {name} ({app['appId']})")
    else:
        client.graph("PATCH", f"/applications/{app['id']}", body)
        print(f"updated app {name} ({app['appId']})")
    return app


def ensure_sp(client: Client, app_id: str) -> dict:
    sp = find_one(client, "servicePrincipals", f"appId eq '{app_id}'")
    return sp or client.graph("POST", "/servicePrincipals", {"appId": app_id})


def assign_role(client: Client, resource_sp: dict, principal_id: str, role: str, label: str) -> None:
    role_id = stable_id(role)
    existing = client.graph("GET", f"/servicePrincipals/{resource_sp['id']}/appRoleAssignedTo?$top=999").get("value", [])
    if any(a["principalId"] == principal_id and a["appRoleId"] == role_id for a in existing):
        print(f"role {role} already assigned to {label}")
        return
    client.graph("POST", f"/servicePrincipals/{resource_sp['id']}/appRoleAssignedTo",
                 {"principalId": principal_id, "resourceId": resource_sp["id"], "appRoleId": role_id})
    print(f"assigned {role} to {label}")


def identity_principal(client: Client, subscription: str, name: str) -> str | None:
    found = client.arm(f"/subscriptions/{subscription}/resourceGroups/{IDENTITY_RG}/providers/"
                       f"Microsoft.ManagedIdentity/userAssignedIdentities/{name}?api-version=2023-01-31")
    return found["properties"]["principalId"] if found else None


def ensure_group_member(client: Client, group: dict, object_id: str, label: str) -> None:
    members = client.graph("GET", f"/groups/{group['id']}/members?$select=id&$top=999").get("value", [])
    if any(m["id"] == object_id for m in members):
        print(f"{label} already in {SQL_GROUP}")
        return
    try:
        client.graph("POST", f"/groups/{group['id']}/members/$ref",
                     {"@odata.id": f"{GRAPH}/directoryObjects/{object_id}"})
    except RuntimeError as error:
        # The members list can lag behind writes; Graph then reports the reference already exists.
        if "already exist" not in str(error):
            raise
        print(f"{label} already in {SQL_GROUP}")
        return
    print(f"added {label} to {SQL_GROUP}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--portal-redirect-uri", default=DEFAULT_REDIRECT)
    parser.add_argument("--subscription", help="Subscription that holds the managed identities (default: az account).")
    args = parser.parse_args()

    client = Client()
    subscription = args.subscription or subprocess.run(
        ["az", "account", "show", "--query", "id", "-o", "tsv"], capture_output=True, text=True,
        shell=sys.platform == "win32", check=True).stdout.strip()
    me = client.graph("GET", "/me?$select=id,userPrincipalName")

    scope_id = stable_id("access_as_user")
    scope = {"id": scope_id, "value": "access_as_user", "type": "User", "isEnabled": True,
             "adminConsentDisplayName": "Access the treasury Control API",
             "adminConsentDescription": "Lets the treasurer portal call the Control API as the signed-in user.",
             "userConsentDisplayName": "Access the treasury Control API",
             "userConsentDescription": "Lets the treasurer portal call the Control API on your behalf."}
    api = ensure_app(client, API_APP, {"appRoles": app_roles(API_ROLES),
                                       "api": {"requestedAccessTokenVersion": 2, "oauth2PermissionScopes": [scope]}})
    client.graph("PATCH", f"/applications/{api['id']}", {"identifierUris": [f"api://{api['appId']}"]})
    api_sp = ensure_sp(client, api["appId"])

    execution = ensure_app(client, EXEC_APP, {"appRoles": app_roles(EXEC_ROLES),
                                              "api": {"requestedAccessTokenVersion": 2}})
    client.graph("PATCH", f"/applications/{execution['id']}", {"identifierUris": [f"api://{execution['appId']}"]})
    exec_sp = ensure_sp(client, execution["appId"])

    spa = ensure_app(client, SPA_APP, {
        "spa": {"redirectUris": [args.portal_redirect_uri]},
        "requiredResourceAccess": [{"resourceAppId": api["appId"],
                                    "resourceAccess": [{"id": scope_id, "type": "Scope"}]}],
    })
    ensure_sp(client, spa["appId"])
    client.graph("PATCH", f"/applications/{api['id']}", {"api": {
        "requestedAccessTokenVersion": 2, "oauth2PermissionScopes": [scope],
        "preAuthorizedApplications": [{"appId": spa["appId"], "delegatedPermissionIds": [scope_id]}]}})

    assign_role(client, api_sp, me["id"], "Treasury.Viewer", me["userPrincipalName"])
    assign_role(client, api_sp, me["id"], "Treasury.Approver", me["userPrincipalName"])
    for identity, sp, role in (("id-treasury-agents-pov-swc", api_sp, "Treasury.Agent"),
                               ("id-treasury-execution-adapter-pov-swc", exec_sp, "Treasury.Execute"),
                               ("id-treasury-reconciliation-pov-swc", exec_sp, "Treasury.Confirmations.Read")):
        principal = identity_principal(client, subscription, identity)
        if principal:
            assign_role(client, sp, principal, role, identity)
        else:
            print(f"skipped {role}: {identity} not found")

    group = find_one(client, "groups", f"displayName eq '{SQL_GROUP}'") or client.graph("POST", "/groups", {
        "displayName": SQL_GROUP, "mailEnabled": False, "securityEnabled": True,
        "mailNickname": SQL_GROUP.replace("-", ""),
        "description": "Entra admin of the treasury ledger SQL server (PoV)."})
    ensure_group_member(client, group, me["id"], me["userPrincipalName"])
    migrator = identity_principal(client, subscription, "id-treasury-migrator-pov-swc")
    if migrator:
        ensure_group_member(client, group, migrator, "id-treasury-migrator-pov-swc")
    else:
        print("migrator identity not deployed yet; re-run after infra/apps.bicep")

    print(json.dumps({"tenantId": api_sp.get("appOwnerOrganizationId"), "apiClientId": api["appId"],
                      "executionClientId": execution["appId"], "spaClientId": spa["appId"],
                      "sqlAdminGroupObjectId": group["id"], "sqlAdminGroupName": SQL_GROUP}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
