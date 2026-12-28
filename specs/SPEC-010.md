# SPEC-010 Extract embedded metadata through ExifTool

Status: implemented

The optional embedded metadata reader extracts grouped JSON for one file or
warms a batch of paths already selected by the ingestion pipeline.

## REQ-001 Report the extractor version and preserve grouped metadata

[ADR-010#DEC-001]

The reader MUST report the ExifTool version with the `exiftool-v1:` prefix.
Read a single file through the filesystem's native path. Preserve every
field from the returned metadata object except `SourceFile`. A reported
`ExifTool:Error`, including one returned by a successful individual process, or failed extraction MUST surface as an application
error. Require a JSON array containing exactly one object for an individual read.

## REQ-002 Use prepared rows only for their original stable path

[ADR-010#DEC-002]

A batch MUST ignore a row whose SourceFile names an unrequested file, associate other rows with their exact input file and reuse each
prepared row at most once while the signature remains stable. Batch exit codes 0 and 1 can contain individually valid rows. A non-array
response supplies no prepared rows and requires the same individual fallback. A failed
batch or a changed, skipped or missing row triggers an independent file
read. A corrupt file in a batch MUST NOT disqualify another valid row.
Skip line-breaking paths in stdin arguments and pass them through the
ordinary argument vector for an individual read, returning that file's grouped metadata.

## Source

The [ingestion guide](../apps/photoflow/README.md) at `5fc2bde` lines
163–165 and 207–210 specifies versioned grouped output, batch fallback,
and signature checks. The adapter and its existing isolated tests establish
the precise native-path and row conventions.
