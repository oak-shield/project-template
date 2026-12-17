"""ELT markers for partner modules (ROLE = "partner"). Checked by ARCH-ELT-001/002.

A partner module (an external provider: an exchange, a public API) only Extracts and Loads. Its models are:
- IngestionRecord: one ingestion from the partner (a downloaded file, an API call or batch):
  where the data came from and when.
- RawRecord: the data exactly as the partner delivered it: its types (a CSV gives text, an API
  may give an integer or a date), no cleaning. Append-only, with a foreign key to its
  IngestionRecord. Cleaning and standardization are the Transform step, in application modules.
"""


class IngestionRecord:
    """One ingestion from a partner: a file, an API call or batch. Raw data points to it."""


class RawRecord:
    """Data exactly as the partner delivered it. Append-only; FK to its IngestionRecord."""
