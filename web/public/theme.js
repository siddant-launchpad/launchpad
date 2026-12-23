// Before the first paint, so the page never flashes in the wrong theme
try { document.documentElement.dataset.theme = localStorage.theme === "light" ? "light" : "dark"; } catch { /* storage is off: dark */ }
