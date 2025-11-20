/** @type {import('postcss-load-config').Config} */
const config = {
  plugins: {
    tailwindcss: {},
    autoprefixer: {},
    // Tailwind v3+ automatically purges unused CSS based on content paths in tailwind.config.ts
    // No need for additional PurgeCSS plugin
  },
};

export default config;
