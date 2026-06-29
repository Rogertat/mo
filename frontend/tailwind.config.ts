import type { Config } from "tailwindcss"

const config = {
  darkMode: ["class"],
  content: [
    "./pages/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./app/**/*.{ts,tsx}",
    "./src/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
    "*.{js,ts,jsx,tsx,mdx}",
  ],
  // Enable JIT mode for better tree-shaking (default in Tailwind v3+)
  // Ensure unused CSS is purged in production
  prefix: "",
  theme: {
    container: {
      center: true,
      padding: "2rem",
      screens: {
        "2xl": "1400px",
      },
    },
    extend: {
      colors: {
        // Design System Colors
        primary: {
          50: "var(--primary-50)",
          200: "var(--primary-200)",
          DEFAULT: "var(--primary)",
          600: "var(--primary-600)",
          700: "var(--primary-700)",
          foreground: "#FFFFFF",
        },
        secondary: {
          DEFAULT: "var(--secondary)",
          foreground: "#FFFFFF",
        },
        gray: {
          50: "var(--gray-50)",
          100: "var(--gray-100)",
          200: "var(--gray-200)",
          300: "var(--gray-300)",
          400: "var(--gray-400)",
          500: "var(--gray-500)",
          600: "var(--gray-600)",
          700: "var(--gray-700)",
          800: "var(--gray-800)",
          900: "var(--gray-900)",
        },
        success: {
          light: "var(--success-light)",
          DEFAULT: "var(--success)",
        },
        warning: {
          light: "var(--warning-light)",
          DEFAULT: "var(--warning)",
        },
        danger: {
          light: "var(--danger-light)",
          DEFAULT: "var(--danger)",
          foreground: "#FFFFFF",
        },
        info: {
          light: "var(--info-light)",
          DEFAULT: "var(--info)",
        },
        // Surface colors
        white: "var(--white)",
        "page-bg": "var(--page-bg)",
        "card-alt": "var(--card-alt)",
        border: "var(--border)",
        // Legacy shadcn colors (for compatibility)
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
        card: {
          DEFAULT: "hsl(var(--card))",
          foreground: "hsl(var(--card-foreground))",
        },
        popover: {
          DEFAULT: "hsl(var(--popover))",
          foreground: "hsl(var(--popover-foreground))",
        },
        muted: {
          DEFAULT: "hsl(var(--muted))",
          foreground: "hsl(var(--muted-foreground))",
        },
        accent: {
          DEFAULT: "hsl(var(--accent))",
          foreground: "hsl(var(--accent-foreground))",
        },
        input: "hsl(var(--input))",
        ring: "hsl(var(--ring))",
        destructive: {
          DEFAULT: "hsl(var(--destructive))",
          foreground: "hsl(var(--destructive-foreground))",
        },
        "goal-blue": {
          DEFAULT: "#E0F2FE", // light blue for background
          border: "#3B82F6", // medium blue for border
        },
        "goal-purple": {
          DEFAULT: "#EDE9FE", // light purple for background
          border: "#8B5CF6", // medium purple for border
        },
        sidebar: {
          DEFAULT: "var(--sidebar)",
          foreground: "var(--sidebar-foreground)",
          primary: "var(--sidebar-primary)",
          "primary-foreground": "var(--sidebar-primary-foreground)",
          accent: "var(--sidebar-accent)",
          "accent-foreground": "var(--sidebar-accent-foreground)",
          border: "var(--sidebar-border)",
          ring: "var(--sidebar-ring)",
        },
      },
      fontFamily: {
        sans: ["var(--font-sans)", "-apple-system", "BlinkMacSystemFont", "sans-serif"],
      },
      fontSize: {
        display: ["var(--text-display)", { lineHeight: "1.25", fontWeight: "700" }],
        h1: ["var(--text-h1)", { lineHeight: "1.35", fontWeight: "600" }],
        h2: ["var(--text-h2)", { lineHeight: "1.4", fontWeight: "600" }],
        h3: ["var(--text-h3)", { lineHeight: "1.4", fontWeight: "600" }],
        h4: ["var(--text-h4)", { lineHeight: "1.5", fontWeight: "600" }],
        "body-lg": ["var(--text-body-lg)", { lineHeight: "1.6", fontWeight: "400" }],
        "body-md": ["var(--text-body-md)", { lineHeight: "1.6", fontWeight: "400" }],
        "body-sm": ["var(--text-body-sm)", { lineHeight: "1.5", fontWeight: "400" }],
        caption: ["var(--text-caption)", { lineHeight: "1.4", fontWeight: "400" }],
        label: ["var(--text-label)", { lineHeight: "1.4", fontWeight: "600" }],
        micro: ["var(--text-micro)", { lineHeight: "1.4", fontWeight: "600" }],
      },
      spacing: {
        "1": "var(--space-1)",
        "2": "var(--space-2)",
        "3": "var(--space-3)",
        "4": "var(--space-4)",
        "5": "var(--space-5)",
        "6": "var(--space-6)",
        "7": "var(--space-7)",
        "8": "var(--space-8)",
        "9": "var(--space-9)",
        "10": "var(--space-10)",
        "11": "var(--space-11)",
        "12": "var(--space-12)",
      },
      borderRadius: {
        sm: "var(--radius-sm)",
        md: "var(--radius-md)",
        lg: "var(--radius-lg)",
        xl: "var(--radius-xl)",
        "2xl": "var(--radius-2xl)",
        full: "var(--radius-full)",
      },
      boxShadow: {
        sm: "var(--shadow-sm)",
        md: "var(--shadow-md)",
        lg: "var(--shadow-lg)",
        xl: "var(--shadow-xl)",
        brand: "var(--shadow-brand)",
        "card-hover": "var(--shadow-card-hover)",
      },
      keyframes: {
        "accordion-down": {
          from: { height: "0" },
          to: { height: "var(--radix-accordion-content-height)" },
        },
        "accordion-up": {
          from: { height: "var(--radix-accordion-content-height)" },
          to: { height: "0" },
        },
        shimmer: {
          "0%": { transform: "translateX(-100%)" },
          "100%": { transform: "translateX(100%)" },
        },
        "button-bounce": {
          "0%, 100%": { transform: "translateY(0)" },
          "50%": { transform: "translateY(-3px)" },
        },
      },
      animation: {
        "accordion-down": "accordion-down 0.2s ease-out",
        "accordion-up": "accordion-up 0.2s ease-out",
        shimmer: "shimmer 2s infinite",
        "button-bounce": "button-bounce 2s ease-in-out infinite",
      },
    },
  },
  plugins: [require("tailwindcss-animate")],
} satisfies Config

export default config
