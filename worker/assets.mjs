// Build the public site. The offline walkthrough uses the same script and styles.
import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, rmSync } from "node:fs";
import { fileURLToPath } from "node:url";

const at = (path) => new URL(path, import.meta.url);
// Needs "npm ci --prefix web" once.
execFileSync("npm", ["run", "demo", "--silent"], {
  cwd: fileURLToPath(at("../web/")),
  stdio: "inherit",
});
rmSync(at("public"), { recursive: true, force: true });
mkdirSync(at("public"));
for (const file of ["demo.js", "demo.css", "style.css"])
  copyFileSync(at("../web/dist/" + file), at("public/" + file));
for (const file of ["index.html", "_headers"])
  copyFileSync(at(file), at("public/" + file));
