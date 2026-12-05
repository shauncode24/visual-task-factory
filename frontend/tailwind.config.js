const c = (name) => `rgb(var(--color-${name}) / <alpha-value>)`;

export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        bg: c("bg"), surface: c("surface"), border: c("border"),
        ink: c("ink"), muted: c("muted"),
        accent: c("accent"), "accent-ink": c("accent-ink"),
        good: c("good"), bad: c("bad"), warn: c("warn"),
      },
    },
  },
};