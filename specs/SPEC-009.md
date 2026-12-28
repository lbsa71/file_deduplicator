# SPEC-009 Look up settlements offline

Status: implemented

The ExifTool adapter converts resolved coordinates to nearest-settlement
observations. The place pipeline owns coordinate validation, cache policy
and the final hierarchy. Unit evidence for this adapter uses a separate
suite from metadata extraction, which passes image paths to ExifTool.

## REQ-001 Identify the offline provider by its dataset

[ADR-009#DEC-001]

The provider MUST resolve the configured executable, and use the explicit
database directory when given even if the implicit dataset is also present, and version the bytes from the selected directory. Otherwise find the database under
`lib/Image/ExifTool` beside the resolved executable. Require `Geolocation.dat`.
Construct the provider version from `exiftool-offline-v1-max100km:` and the
lowercase SHA-256 digest of `Geolocation.dat` followed by `Geolocation.pm`
when that optional file exists.

## REQ-002 Query coordinates in one offline process

[ADR-009#DEC-002]

The provider MUST submit one ExifTool process per batch and request JSON
numeric output, preserving coordinate order. Each request uses the configured
database and a 100-kilometre search radius. The process receives coordinates
and database arguments only. It MUST NOT receive photo paths or perform
network geocoding. Reject a database path, latitude or longitude containing a line break with a ValueError before launching the process. The offline process has a 120-second timeout.

## REQ-003 Return one place observation for each input

[ADR-009#DEC-002]

The provider MUST decode one singleton JSON array containing a JSON object per query in request order.
For each observation, preserve any city, subregion, region, country code,
country name and distance supplied by ExifTool under the adapter's field
names. Keep an empty object when no settlement is supplied. Allow process
exit status 1 when complete output is available. Reject other nonzero
statuses, subprocess errors (including a reported process failure or timeout), malformed response framing (including a
singleton array containing a null or non-object value) and any result count
that differs from the input count. A failed batch supplies no partial results, even if an earlier coordinate was decoded successfully. A successful process with
empty output fails a nonempty query batch because the result count is zero.

## Source

The [accepted offline geocoding decision](../apps/web/spec/adr/0002-place-hierarchies-and-offline-geocoding.md)
at `5fc2bde` lines 16–26 and 41–46 requires offline batch lookup, provider
identity, capped distance and empty outcomes. The
[ingestion guide](../apps/photoflow/README.md) at the same revision, lines 3–8,
records the operator options. The adapter at that revision establishes the
process and response contract.
