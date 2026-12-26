// Scale the full screen layout with the root type size. Keep hairlines,
// printed receipts and viewport units independent of desktop magnification.
module.exports = {
  plugins: [{
    postcssPlugin: "bookhub-screen-scale",
    Once(root) {
      root.walkDecls(decl => {
        for (let rule = decl.parent; rule; rule = rule.parent) {
          if (rule.name === "media" && /\bprint\b/.test(rule.params)) return;
        }
        if (decl.value.includes("url(")) return;
        decl.value = decl.value.replace(/(\d*\.?\d+)px\b/g, (raw, px) =>
          Number(px) <= 1 ? raw : Number(px) / 16 + "rem");
      });
      // The 900px layout reaches full 125% scale at 1125px. Align the
      // wider breakpoints with the same effective viewport as browser zoom.
      root.walkAtRules("media", rule => {
        if (/\bprint\b/.test(rule.params)) return;
        rule.params = rule.params.replace(/((?:min|max)-width:\s*)(\d+)px/g, (raw, prefix, px) =>
          Number(px) < 900 ? raw : prefix + Math.round(Number(px) * 1.25) + "px");
      });
    },
  }],
};
