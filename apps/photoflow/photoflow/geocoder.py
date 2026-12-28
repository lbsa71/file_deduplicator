"""Offline ExifTool adapter. No image reads or network requests."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess


class ExifToolGeocoder:
    # @spec SPEC-009#REQ-001 @adr ADR-009#DEC-001
    def __init__(self, executable="exiftool", database=None):
        self.executable = shutil.which(executable) or executable
        self.database = (
            Path(database)
            if database
            else Path(self.executable).resolve().parent / "lib/Image/ExifTool"
        )
        digest = hashlib.sha256()
        # @spec SPEC-009#REQ-001 @adr ADR-009#DEC-001
        for name in ("Geolocation.dat", "Geolocation.pm"):
            path = self.database / name
            if path.exists():
                digest.update(path.read_bytes())
            elif name == "Geolocation.dat":
                raise ValueError(
                    "ExifTool geolocation database missing; configure --geodir"
                )
        self.version = "exiftool-offline-v1-max100km:" + digest.hexdigest()

    # @spec SPEC-009#REQ-002 @spec SPEC-009#REQ-003 @adr ADR-009#DEC-002
    def lookup_many(self, locations):
        # @spec SPEC-009#REQ-002 @adr ADR-009#DEC-002
        database = str(self.database)
        if '\r' in database or '\n' in database:
            raise ValueError("Offline geolocation database path contains a line break")
        args = []
        for location in locations:
            # @spec SPEC-009#REQ-002 @adr ADR-009#DEC-002
            coordinates = f"{location['latitude']},{location['longitude']}"
            if '\r' in coordinates or '\n' in coordinates:
                raise ValueError("Offline geolocation coordinates contain a line break")
            args.extend(
                [
                    "-api",
                    f"GeoDir={database}",
                    "-api",
                    "GeolocMaxDist=100",
                    "-api",
                    f"geolocation={coordinates}",
                    "-j",
                    "-n",
                    "-execute",
                ]
            )
        # @spec SPEC-009#REQ-002 @spec SPEC-009#REQ-003 @adr ADR-009#DEC-002
        try:
            result = subprocess.run(
                [self.executable, "-@", "-"],
                input="\n".join(args) + "\n",
                capture_output=True,
                text=True,
                timeout=120,
            )
        except subprocess.SubprocessError as error:
            raise ValueError("Offline geolocation process failed") from error
        # @spec SPEC-009#REQ-003 @adr ADR-009#DEC-002
        if result.returncode not in (0, 1):
            raise ValueError("Offline geolocation failed: " + result.stderr[:300])
        decoder = json.JSONDecoder()
        text = result.stdout
        rows = []
        # @spec SPEC-009#REQ-003 @adr ADR-009#DEC-002
        while text.strip():
            text = text.lstrip()
            value, end = decoder.raw_decode(text)
            # @spec SPEC-009#REQ-003 @adr ADR-009#DEC-002
            if not isinstance(value, list) or len(value) != 1 or not isinstance(value[0], dict):
                raise ValueError("Unexpected geolocation output")
            raw = value[0]
            # @spec SPEC-009#REQ-003 @adr ADR-009#DEC-002
            fields = {
                "GeolocationCity": "city",
                "GeolocationSubregion": "subregion",
                "GeolocationRegion": "region",
                "GeolocationCountryCode": "country_code",
                "GeolocationCountry": "country",
                "GeolocationDistance": "distance_km",
            }
            rows.append(
                {field: raw[key] for key, field in fields.items() if key in raw}
            )
            text = text[end:]
        # @spec SPEC-009#REQ-003 @adr ADR-009#DEC-002
        if len(rows) != len(locations):
            raise ValueError("Geolocation result count does not match inputs")
        return rows
