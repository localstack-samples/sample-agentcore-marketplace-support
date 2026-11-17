# Fonts

The web app uses the LocalStack typefaces from the Website & Docs design system. The files are in
`public/fonts/aeonik/`:

| CSS family    | Used for                                     | Files                                                       |
|---------------|----------------------------------------------|-------------------------------------------------------------|
| `Aeonik Pro`  | Body text and headings (400, 500)            | `AeonikPro-Regular.woff2`, `AeonikPro-Medium.woff2`         |
| `Aeonik Fono` | Nav tabs, labels, badges, buttons (400, 500) | `aeonikfonopro-regular.woff2`, `aeonikfonopro-medium.woff2` |
| `Aeonik Mono` | Ticket and order IDs (400)                   | `AeonikMono-Regular.woff2`                                  |

Aeonik is a licensed font from CoType Foundry, licensed to LocalStack. Do not reuse these files
outside LocalStack projects. If a file is missing, the app falls back to the system sans-serif
and monospace fonts.
