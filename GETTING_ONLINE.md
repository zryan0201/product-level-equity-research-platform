# ProductIntel demo checklist

Choose the workflow that fits your goal. You do not need to publish a copy of this repository or set up a cloud account to run a demo.

| Goal | Start here |
| --- | --- |
| Explore the live website | [Open ProductIntel](https://product-intel-297.netlify.app) |
| Install the desktop web demo | [Windows, macOS and Linux setup](README.md#run-it) |
| Activate the extended SEC listing directory | [Optional live features](DEPLOY.md#optional-live-features) |
| Host your own API and frontend | [Deployment guide](DEPLOY.md#hosted-deployment) |

## Verify your copy

1. After installation, run `py -3.11 run_local.py --check` on Windows or `python3.11 run_local.py --check` on macOS/Linux. The check starts both servers, verifies search and four data stores, and exits.
2. Start again without `--check` and open the URL printed after `ProductIntel:`. Never assume a port if another server is already running.
3. Search for `CIEN` and open its profile. Search for `PLTR`, choose **Product comparison**, inspect an evidence link and export a brief.
4. To verify the browser workflow automatically, stop the local servers with Ctrl+C, then rerun the launcher with `--browser-test`. This optional test needs Google Chrome.
5. To try a company outside the included snapshot, use the [hosted filing comparison](https://product-intel-297.netlify.app/listing/HOOD?agent=filings&against=IBKR) or enable the live features locally.

The checked-in snapshot is independent of the live listing feed. Fresh filings, third-party search, official pages and third-party hosting can be unavailable even when local installation succeeds. See [troubleshooting](DEPLOY.md#troubleshooting) for recovery steps.
