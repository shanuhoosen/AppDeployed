// Copies the widget into dist/ with its version in the header. No bundler: the source is already one file.
const fs = require("fs");
const path = require("path");
const pkg = require("../package.json");
const src = fs.readFileSync(path.join(__dirname, "..", "src", "changecubed-widget.js"), "utf8");
fs.mkdirSync(path.join(__dirname, "..", "dist"), { recursive: true });
fs.writeFileSync(path.join(__dirname, "..", "dist", "changecubed-widget.js"), `/* v${pkg.version} */\n${src}`);
console.log(`dist/changecubed-widget.js v${pkg.version}`);
