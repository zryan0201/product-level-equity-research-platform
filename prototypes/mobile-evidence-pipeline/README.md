# Ciena Evidence Pipeline (Flutter Prototype)

This is the earlier, self-contained research path that established the
source-to-product-to-comparison model. It is separate from the FastAPI serving
snapshot at the repository root. Ciena is the full comparison case; Cisco and
Robinhood exercise anchor extraction with different source and routing inputs.

Run from this directory:

~~~sh
python -m pip install -r requirements.txt
python -m unittest discover -v
python -m scripts.build_full_pipeline --backend-only
python -m scripts.mobile_job_api --host 127.0.0.1 --port 8010
~~~

The rebuild reads the committed source inventory and curated seed registry.
It downloads uncached public documents, so network access is needed. Ciena
does not depend on prebuilt Robinhood or Cisco artifacts. Once Ciena is built,
submit HOOD or CSCO to the local job API to extract those anchors from their
included source inventories. They do not have comparison-ready workspaces.

The published Ciena earnings presentation uses the SEC exhibit. Some other
optional investor-site sources remain unavailable. Fetch results are recorded
in the generated sources.json so the seed inventory stays unchanged, and a
comparison cannot cite an unavailable source. The required SEC FY2025 Form 10-K
is pinned for reproducibility, not presented as the latest filing.

The full audit evaluated 42 candidate Ciena pairs and retained 14 across five
eligible peers. The pipeline records technology, deployment, and use-case
overlap in its match audit. It distinguishes disclosed segment revenue from a
product's segment membership and calls a product description summary a summary,
not a quotation. These are review candidates, not a measured accuracy rate or
proof that two products can replace one another.

The file-backed job API is for one local process. It serializes builds and marks
interrupted jobs as failed after a restart. The Flutter code is included as a
prototype. Run the full pipeline without --backend-only to regenerate its
assets when working on Flutter.
