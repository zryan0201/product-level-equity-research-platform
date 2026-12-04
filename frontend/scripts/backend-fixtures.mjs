import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const repositoryRoot = new URL("../../", import.meta.url);
const backendRoot = existsSync(new URL("product_intel.db", repositoryRoot))
  ? repositoryRoot
  : new URL("app_backend/", repositoryRoot);

export const databasePath = fileURLToPath(new URL("product_intel.db", backendRoot));

function snapshotFiles(folder) {
  const root = new URL("data/" + folder + "/", backendRoot);
  const manifest = new URL("current.json", root);
  const pointer = JSON.parse(readFileSync(manifest));
  return [manifest, new URL(pointer.file, root)];
}

export function readSnapshot(folder) {
  return JSON.parse(readFileSync(snapshotFiles(folder)[1]));
}

export function protectedSnapshotPaths() {
  return [databasePath, ...["company_information", "offering_profiles", "product_revenue"]
    .flatMap(folder => snapshotFiles(folder).map(fileURLToPath))];
}
