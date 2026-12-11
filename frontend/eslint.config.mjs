import nextVitals from "eslint-config-next/core-web-vitals";
import nextTypescript from "eslint-config-next/typescript";

const config = [
  ...nextVitals,
  ...nextTypescript,
  {
    // Data loading in effects is intentional here (client-only PWA pages).
    rules: { "react-hooks/set-state-in-effect": "off" },
  },
  { ignores: [".next/**", "out/**", "node_modules/**", "next-env.d.ts", "public/sw.js"] },
];

export default config;
