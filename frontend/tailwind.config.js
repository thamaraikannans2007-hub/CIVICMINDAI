/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        civic: {
          50: "#eef6ff",
          100: "#d9eaff",
          200: "#bcdaff",
          300: "#8ec2ff",
          400: "#599fff",
          500: "#337bff",
          600: "#1d5bf5",
          700: "#1646e1",
          800: "#183ab6",
          900: "#1a368f",
          950: "#0b1f52",
        },
        teal: {
          400: "#2dd4bf",
          500: "#14b8a6",
          600: "#0d9488",
          700: "#0f766e",
        },
        ink: {
          900: "#0b1626",
          800: "#122033",
          700: "#1b2c45",
          600: "#33465f",
          500: "#5a6c85",
          400: "#8797ab",
          300: "#b6c2d1",
          200: "#dde4ec",
          100: "#eef2f7",
          50: "#f7f9fc",
        },

      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        display: ["Sora", "Inter", "ui-sans-serif", "sans-serif"],
      },
      boxShadow: {
        card: "0 1px 2px rgba(11,22,38,0.04), 0 8px 24px -12px rgba(11,22,38,0.18)",
        lift: "0 18px 40px -24px rgba(11,22,38,0.45)",
      },
      keyframes: {
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(14px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "fade-in": { "0%": { opacity: "0" }, "100%": { opacity: "1" } },
        "slide-in": {
          "0%": { opacity: "0", transform: "translateX(24px)" },
          "100%": { opacity: "1", transform: "translateX(0)" },
        },
        pulse_ring: {
          "0%": { boxShadow: "0 0 0 0 rgba(20,184,166,0.45)" },
          "100%": { boxShadow: "0 0 0 12px rgba(20,184,166,0)" },
        },
      },
      animation: {
        "fade-up": "fade-up 0.6s cubic-bezier(0.22,1,0.36,1) both",
        "fade-in": "fade-in 0.4s ease-out both",
        "slide-in": "slide-in 0.3s ease-out both",
        "pulse-ring": "pulse_ring 1.8s ease-out infinite",
      },
    },
  },
  plugins: [],
};
