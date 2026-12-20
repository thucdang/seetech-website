import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        seetech: {
          topbar: "#2B2B2B",
          header: "#151515",
          nav: "#262321",
          copyright: "#1E1B1A",
          search: "#403E3C",
          amber: "#FFAA00",
          gold: "#F4A137",
          orange: "#FF5C00",
          surface: "#EFEFEF",
          border: "#EAEAEA",
          ink: "#1C1C1C",
          body: "#474747",
          muted: "#B3B3B3",
          wordmark: "#2FB344",
        },
      },
      fontFamily: {
        sans: ["var(--font-jakarta)", "Inter", "Arial", "sans-serif"],
      },
    },
  },
  plugins: [],
};

export default config;
