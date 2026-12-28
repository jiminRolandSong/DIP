// Render the editable diagrams for Markdown clients without Mermaid support.
const { chromium } = require("@playwright/test");
const fs = require("node:fs");
const path = require("node:path");
const dir = path.resolve(__dirname, "../docs/diagrams");

async function render() {
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH,
  });
  try {
    const page = await browser.newPage({
      viewport: { width: 2000, height: 2000 },
      deviceScaleFactor: 2,
    });
    await page.route("**/*", (r) => r.abort());
    await page.setContent(
      "<style>body{margin:0;background:#0d1725}main{padding:20px;display:inline-block}svg{display:block;max-width:none!important}</style><main></main>",
    );
    await page.addScriptTag({
      path: require.resolve("mermaid/dist/mermaid.min.js"),
    });
    await page.evaluate(() =>
      mermaid.initialize({
        startOnLoad: false,
        securityLevel: "strict",
        theme: "base",
        themeVariables: {
          darkMode: true,
          background: "#0d1725",
          fontFamily: "Arial, sans-serif",
          fontSize: "19px",
          primaryColor: "#15374a",
          primaryBorderColor: "#4ed8bd",
          actorLineColor: "#2e445c",
          primaryTextColor: "#f0f9ff",
          secondaryColor: "#22334b",
          tertiaryColor: "#112236",
          lineColor: "#80b9e8",
          edgeLabelBackground: "#0d1725",
          textColor: "#f0f9ff",
          actorBkg: "#15374a",
          actorBorder: "#4ed8bd",
          actorTextColor: "#f0f9ff",
          signalColor: "#80b9e8",
          signalTextColor: "#f0f9ff",
          clusterBkg: "#112236",
          clusterBorder: "#456489",
          titleColor: "#f0f9ff",
        },
        flowchart: {
          useMaxWidth: false,
          curve: "linear",
          nodeSpacing: 22,
          rankSpacing: 30,
          padding: 10,
          wrappingWidth: 150,
        },
        sequence: {
          useMaxWidth: false,
          wrap: true,
          width: 92,
          actorMargin: 12,
          mirrorActors: false,
        },
      }),
    );
    for (const file of fs.readdirSync(dir).filter((f) => f.endsWith(".mmd"))) {
      const source = fs.readFileSync(path.join(dir, file), "utf8");
      await page.evaluate(async (source) => {
        document.querySelector("main").replaceChildren();
        const { svg } = await mermaid.render("figure", source);
        document.querySelector("main").innerHTML = svg;
        await document.fonts.ready;
      }, source);
      const main = page.locator("main");
      await main.screenshot({
        path: path.join(dir, file.replace(/mmd$/, "png")),
      });
      console.log(file, await main.boundingBox());
    }
  } finally {
    await browser.close();
  }
}
render();
