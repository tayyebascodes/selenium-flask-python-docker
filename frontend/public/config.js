// Runtime configuration: API calls go to the same origin as the page.
// nginx forwards /api/ to the backend service.
window.__API_URL__ = window.location.origin;
