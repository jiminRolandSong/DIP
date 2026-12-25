// Copy the reviewed live page. The gateway and the Worker serve the same bytes.
import { copyFileSync, mkdirSync, rmSync } from "node:fs";

const at = (path) => new URL(path, import.meta.url);
rmSync(at("public"), { recursive: true, force: true });
mkdirSync(at("public"));
for (const file of ["index.html", "live.css", "live.js"])
  copyFileSync(at("../dip/live/" + file), at("public/" + file));
copyFileSync(at("_headers"), at("public/_headers"));
