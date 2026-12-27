import { createAuthClient } from "@neon/auth";
import "./style.css";

const AUTH_URL = import.meta.env.VITE_NEON_AUTH_URL;
const app = document.querySelector("#app");

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function currentParams() {
  return new URLSearchParams(window.location.search);
}

function makeAuthClient() {
  if (!AUTH_URL || !AUTH_URL.startsWith("https://")) {
    throw new Error("The Staging Neon Auth URL is not configured.");
  }
  return createAuthClient(AUTH_URL);
}

function isSignedIn(result) {
  const data = result?.data;
  return Boolean(data?.session || data?.user);
}

async function continueAuthorization(auth) {
  return auth.oauth2.continue({ selected: true });
}

function isExpiredOAuthRequest(error) {
  return error?.status === 400 ||
    error?.statusCode === 400 ||
    error?.response?.status === 400;
}

function buildCard(title, subtitle) {
  const shell = el("section", undefined, "auth-card glass-panel");
  shell.id = "security";
  shell.setAttribute("aria-labelledby", "auth-title");
  shell.append(el("p", "SECURE ACCESS · STAGING", "eyebrow"));
  const heading = el("h1", title);
  heading.id = "auth-title";
  shell.append(heading, el("p", subtitle, "muted"));
  return shell;
}

function mountPortal(card, page = "login") {
  const shell = el("div", undefined, "portal-shell");
  const header = el("header", undefined, "topbar");
  const brand = el("a", undefined, "brand");
  brand.href = "/";
  brand.setAttribute("aria-label", "AETHER AI home");
  brand.append(el("span", "✦", "brand-mark"), el("span", "AETHER", "brand-name"), el("span", "AI", "brand-ai"));
  const nav = el("nav", undefined, "top-nav");
  [["Home", "#home"], ["Features", "#features"], ["Security", "#security"], ["Help", "#help"]].forEach(([label, href]) => {
    const link = el("a", label);
    link.href = href;
    if (href.startsWith("mailto:")) link.setAttribute("aria-label", "Contact support");
    nav.append(link);
  });
  const stage = el("span", "STAGING", "stage-pill");
  header.append(brand, nav, stage);

  const main = el("main", undefined, "main-layout");
  const hero = el("section", undefined, "hero-panel");
  hero.id = "home";
  hero.append(el("p", "YOUR UNIVERSE. YOUR AI.", "hero-kicker"));
  hero.append(el("h2", "Dream beyond limits.\nBuild with AETHER.", "hero-title"));
  hero.append(el("p", "One intelligent companion for your ideas, everyday tasks and next big move.", "hero-copy"));
  const logoLockup = el("div", undefined, "hero-logo-lockup");
  logoLockup.setAttribute("aria-label", "AETHER AI");
  logoLockup.append(el("span", "✦", "hero-logo-symbol"), el("span", "AETHER", "hero-logo-name"), el("span", "AI", "hero-logo-ai"));
  hero.append(logoLockup);
  hero.append(el("p", "Explore · Learn · Create · Grow", "hero-tagline"));

  const features = el("div", undefined, "feature-grid");
  features.id = "features";
  [["◉", "Voice Assistant"], ["⌁", "BGMI Assistant"], ["◈", "Finance Updates"], ["✧", "Social Tools"], ["＋", "SOS & Recovery"]].forEach(([symbol, label]) => {
    const item = el("div", undefined, "feature-item");
    item.append(el("span", symbol, "feature-icon"), el("span", label));
    features.append(item);
  });
  hero.append(features);

  const authArea = el("section", undefined, "auth-area");
  authArea.append(card);
  main.append(hero, authArea);

  const footer = el("footer", undefined, "portal-footer");
  footer.id = "help";
  footer.append(el("span", "✧ Neon Auth · Staging environment", "footer-status"));
  footer.append(el("span", "AETHER AI · Secure access experience", "footer-note"));
  shell.append(header, main, footer);
  app.replaceChildren(shell);
}

function addField(form, labelText, type, name, autocomplete) {
  const label = el("label", labelText, "field-label");
  const input = document.createElement("input");
  input.type = type;
  input.name = name;
  input.autocomplete = autocomplete;
  input.required = true;
  input.maxLength = type === "email" ? 254 : 128;
  label.append(input);
  form.append(label);
  return input;
}

function showMessage(message, kind = "info") {
  const card = buildCard("AETHER access", "Your secure Staging sign-in experience.");
  const box = el("p", message, `notice ${kind}`);
  box.setAttribute("role", kind === "error" ? "alert" : "status");
  card.append(box);
  mountPortal(card, "message");
}

async function renderLogin(auth) {
  const params = currentParams();
  const prompt = (params.get("prompt") || "").split(/\s+/);
  const oauthVisit = params.has("sig") || params.has("ba_param");
  const mustAuthenticateAgain = prompt.includes("login") || prompt.includes("create");

  if (oauthVisit && !mustAuthenticateAgain) {
    try {
      const session = await auth.getSession();
      if (isSignedIn(session)) {
        await continueAuthorization(auth);
        return;
      }
    } catch (error) {
      if (isExpiredOAuthRequest(error)) {
        showMessage("This sign-in link has expired. Return to your MCP app and start the connection again.", "error");
        return;
      }
      // Network/session errors fall through to the sign-in form.
    }
  }

  let mode = "signin";
  const card = buildCard("Welcome to AETHER World", "Step into your own intelligent universe.");
  const form = document.createElement("form");
  const email = addField(form, "Email address", "email", "email", "email");
  const password = addField(form, "Password", "password", "password", "current-password");
  const name = addField(form, "Your name", "text", "name", "name");
  name.hidden = true;
  name.required = false;

  const submit = el("button", "Sign in", "primary");
  submit.type = "submit";
  const toggle = el("button", "Create an account", "text-button");
  toggle.type = "button";
  const status = el("p", "", "form-status");
  status.setAttribute("role", "status");

  toggle.addEventListener("click", () => {
    mode = mode === "signin" ? "signup" : "signin";
    name.hidden = mode !== "signup";
    name.required = mode === "signup";
    password.autocomplete = mode === "signup" ? "new-password" : "current-password";
    submit.textContent = mode === "signup" ? "Create account" : "Sign in";
    toggle.textContent = mode === "signup" ? "I already have an account" : "Create an account";
    card.querySelector("h1").textContent = mode === "signup" ? "Create your account" : "Welcome to AETHER World";
    card.querySelector(".muted").textContent = mode === "signup" ? "Start your journey with AETHER AI." : "Step into your own intelligent universe.";
  });

  form.append(submit, toggle, status);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    submit.disabled = true;
    status.textContent = "Please wait…";
    try {
      const credentials = { email: email.value.trim(), password: password.value };
      const result = mode === "signup"
        ? await auth.signUp.email({ ...credentials, name: name.value.trim() })
        : await auth.signIn.email(credentials);
      if (result?.error) throw new Error(result.error.message || "Sign-in failed.");
      if (oauthVisit && !result?.data?.redirect) {
        await continueAuthorization(auth);
        return;
      }
      status.textContent = mode === "signup"
        ? "Account created. Follow any verification instructions, then return to your MCP client."
        : "Signed in.";
    } catch (error) {
      status.textContent = error?.message || "Unable to sign in. Please try again.";
    } finally {
      submit.disabled = false;
    }
  });

  card.append(form);
  card.append(el("p", "Your credentials are handled by the configured Neon Auth service.", "fine-print"));
  if (oauthVisit) card.append(el("p", "After sign-in, AETHER will return you to the requested access approval.", "fine-print"));
  mountPortal(card);
}

async function renderConsent(auth) {
  const params = currentParams();
  const clientId = params.get("client_id");
  if (!clientId) {
    showMessage("This approval request is missing its client information. Return to your MCP app and try again.", "error");
    return;
  }

  try {
    const session = await auth.getSession();
    if (!isSignedIn(session)) {
      const next = new URLSearchParams(params);
      next.set("page", "login");
      window.location.replace(`/?${next.toString()}`);
      return;
    }
  } catch {
    showMessage("Unable to verify your sign-in session. Please reload and try again.", "error");
    return;
  }

  const card = buildCard("Review access", "Check the application details before granting access.");
  const clientHeading = el("h2", "Application details");
  card.append(clientHeading);
  const details = el("dl", undefined, "details");
  const addDetail = (label, value) => {
    if (!value) return;
    details.append(el("dt", label));
    details.append(el("dd", value));
  };

  try {
    const result = await auth.oauth2.publicClient({ query: { client_id: clientId } });
    if (result?.error || !result?.data) throw new Error("Unable to verify this application.");
    const client = result.data;
    clientHeading.textContent = client.client_name || "An application";
    addDetail("Application website", client.client_uri || "Not provided");
    addDetail("Requested permissions", params.get("scope") || "No scope details supplied");
    addDetail("Protected resource", params.get("resource") || "AETHER Staging MCP");
    const redirect = params.get("redirect_uri");
    if (redirect) {
      try { addDetail("Returns to", new URL(redirect).host); }
      catch { addDetail("Returns to", "Client redirect provided"); }
    }
    card.append(details, el("p", "Only approve if you recognize this application and agree to the requested access.", "fine-print"));

    const actions = el("div", undefined, "actions");
    const allow = el("button", "Allow access", "primary");
    const deny = el("button", "Deny", "secondary");
    allow.type = deny.type = "button";
    const status = el("p", "", "form-status");
    status.setAttribute("role", "status");

    async function answer(accept) {
      allow.disabled = deny.disabled = true;
      status.textContent = "Submitting your choice…";
      try {
        const response = await auth.oauth2.consent({ accept });
        if (response?.error) throw new Error(response.error.message || "Unable to submit your choice.");
      } catch (error) {
        status.textContent = error?.message || "Unable to submit your choice. Please try again.";
        allow.disabled = deny.disabled = false;
      }
    }
    allow.addEventListener("click", () => answer(true));
    deny.addEventListener("click", () => answer(false));
    actions.append(allow, deny);
    card.append(actions, status);
    mountPortal(card, "consent");
  } catch (error) {
    showMessage(error?.message || "Unable to load the application details.", "error");
  }
}

async function start() {
  try {
    const auth = makeAuthClient();
    const page = window.location.pathname.replace(/\\/+$/, "") === "/consent"
      ? "consent"
      : currentParams().get("page");
    if (page === "consent") await renderConsent(auth);
    else await renderLogin(auth);
  } catch (error) {
    showMessage(error?.message || "The authentication page could not be loaded.", "error");
  }
}

start();
