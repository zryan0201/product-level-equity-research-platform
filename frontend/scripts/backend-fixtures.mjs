import { existsSync, readFileSync } from "node:fs";

const repositoryRoot = new URL("../../", import.meta.url);
const backendRoot = existsSync(new URL("product_intel.db", repositoryRoot))
  ? repositoryRoot
  : new URL("app_backend/", repositoryRoot);

export function readSnapshot(folder) {
  const root = new URL("data/" + folder + "/", backendRoot);
  const pointer = JSON.parse(readFileSync(new URL("current.json", root)));
  return JSON.parse(readFileSync(new URL(pointer.file, root)));
}
