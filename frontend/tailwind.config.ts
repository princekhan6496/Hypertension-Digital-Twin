import type { Config } from 'tailwindcss';
const config: Config = { content: ['./app/**/*.{js,ts,jsx,tsx}', './components/**/*.{js,ts,jsx,tsx}'], theme: { extend: { colors: { ink: '#17211d', muted: '#77827c', line: '#e7ece8', canvas: '#f6f8f6', accent: '#256b54' }, boxShadow: { soft: '0 8px 30px rgba(28,48,38,.05)' } } }, plugins: [] };
export default config;
