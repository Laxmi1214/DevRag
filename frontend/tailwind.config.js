/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      colors: {
        ink: '#0f172a',
        panel: '#f5f7fa',
        brand: '#2563eb',
      },
      boxShadow: {
        card: '0 1px 2px rgba(15, 23, 42, 0.04), 0 8px 24px -16px rgba(15, 23, 42, 0.12)',
        'card-hover': '0 4px 12px rgba(15, 23, 42, 0.06), 0 12px 28px -14px rgba(37, 99, 235, 0.14)',
        brand: '0 6px 18px -6px rgba(37, 99, 235, 0.55)',
      },
    },
  },
  plugins: [],
};
