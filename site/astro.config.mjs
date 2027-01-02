// @ts-check
import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';
import tailwindcss from '@tailwindcss/vite';

// https://astro.build/config
export default defineConfig({
  site: 'https://mcp-tool-shop-org.github.io',
  base: '/comfy-preflight',
  integrations: [
    starlight({
      title: 'comfy-preflight',
      logo: {
        // A LOCAL file — external HTTPS URLs fail Vite's ESM loader. The square gate icon
        // rather than the wide wordmark: a 2.96:1 wordmark in a Starlight header shrinks to
        // an unreadable smear, and the icon is a purpose-drawn second drawing, not a crop.
        // Empty alt because `replacesTitle: false` renders the visible site title beside it.
        src: './src/assets/icon.png',
        alt: '',
        replacesTitle: false,
      },
      components: {
        Search: './src/components/Search.astro',
        MarkdownContent: './src/components/MarkdownContent.astro',
      },
      description: 'A gate that runs on a ComfyUI workflow graph in the seconds before submission and halts a submission that would spend credits producing a known-wrong result. Zero-prerequisite npx launcher — no Python needed.',
      disable404Route: true,
      social: [
        { icon: 'github', label: 'GitHub', href: 'https://github.com/mcp-tool-shop-org/comfy-preflight' },
      ],
      sidebar: [
        { label: 'Handbook', items: [{ autogenerate: { directory: 'handbook' } }] },
      ],
      customCss: ['./src/styles/starlight-custom.css'],
    }),
  ],
  vite: {
    plugins: [tailwindcss()],
  },
});
