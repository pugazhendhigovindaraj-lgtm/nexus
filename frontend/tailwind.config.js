/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        nexus: {
          bg: "#071626",
          secondary: "#0D2033",
          card: "#122B40",
          elevated: "#18374D",
          teal: "#18AE94",
          mint: "#70DCC2",
          gold: "#D7AB5B",
          text: "#F4F8FA",
          muted: "#B4C4CF",
          warn: "#E6A94E",
          critical: "#EF6F6C",
          border: "#29445A"
        }
      }
    }
  },
  plugins: []
}
