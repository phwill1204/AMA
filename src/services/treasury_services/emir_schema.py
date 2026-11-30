"""Pinned ESMA EMIR REFIT incoming schema. Downloaded at build time, never per request."""

import hashlib
import io
from functools import lru_cache
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from lxml import etree

URL = "https://www.esma.europa.eu/sites/default/files/emir_refit_-_incoming_messages_-_final_-_v1.0.0.zip"
NAME = "auth.030.001.03_ESMAUG_DATTAR_1.1.0.xsd"
SHA256 = "cdff94d4b4de8dc5b6981190c2130622b68a77c26cda0bf813fd4c1f2fd06a7a"
SCHEMA_PATH = Path(__file__).with_name(NAME)


def extract(archive: ZipFile) -> bytes:
    [member] = [name for name in archive.namelist() if name.endswith("/" + NAME)]
    data = archive.read(member)
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError(f"ESMA schema checksum mismatch: {NAME}")
    return data


@lru_cache(maxsize=1)
def schema() -> etree.XMLSchema:
    data = SCHEMA_PATH.read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError(f"ESMA schema checksum mismatch: {NAME}")
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    return etree.XMLSchema(etree.fromstring(data, parser))


if __name__ == "__main__":
    with urlopen(URL, timeout=60) as response, ZipFile(io.BytesIO(response.read())) as archive:
        SCHEMA_PATH.write_bytes(extract(archive))
