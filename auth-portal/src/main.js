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

function showMessage(message, kind = "info") {
  const box = el("p", message, `notice ${kind}`);
  box.setAttribute("role", kind === "error" ? "alert" : "status");
  app.replaceChildren(box);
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
  await auth.oauth2.continue({ selected: true });
}

function buildCard(title, subtitle) {
  const shell = el("section", undefined, "card");
  shell.append(el("p", "AETHER AI", "eyebrow"));
  shell.append(el("h1", title));
  shell.append(el("p", subtitle, "muted"));
  return shell;
}

function addField(form, labelText, type, name, autocomplete) {
  const label = el("label", labelText);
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
    } catch {
      // A missing/expired session falls through to the sign-in form.
    }
  }

  let mode = "signin";
  const card = buildCard("Sign in securely", "Use your AETHER Staging account to continue.");
  const form = document.createElement("form");
  form.noValidate = false;
  const email = addField(form, "Email address", "email", "email", "email");
  const password = addField(form, "Password", "password", "password", mode === "signup" ? "new-password" : "current-password");
  const name = addField(form, "Name", "text", "name", "name");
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
    card.querySelector("h1").textContent = mode === "signup" ? "Create your account" : "Sign in securely";
  });

  form.append(submit, toggle, status);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    submit.disabled = true;
    status.textContent = "Please wait…";
    try {
      const credentials = {
        email: email.value.trim(),
        password: password.value
      };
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
  if (oauthVisit) {
    card.append(el("p", "After sign-in, AETHER will return you to the requested access approval.", "fine-print"));
  }
  app.replaceChildren(card);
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

  const card = buildCard("Approve access?", "Review the application and requested access before continuing.");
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
    card.append(el("h2", client.client_name || "An application"));
    addDetail("Application website", client.client_uri || "Not provided");
    addDetail("Requested permissions", params.get("scope") || "No scope details supplied");
    addDetail("Protected resource", params.get("resource") || "AETHER Staging MCP");
    const redirect = params.get("redirect_uri");
    if (redirect) {
      try { addDetail("Returns to", new URL(redirect).host); }
      catch { addDetail("Returns to", "Client redirect provided"); }
    }
    card.append(details);
    card.append(el("p", "Only approve if you recognize this application and agree to the requested access.", "fine-print"));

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
    app.replaceChildren(card);
  } catch (error) {
    showMessage(error?.message || "Unable to load the application details.", "error");
  }
}

async function start() {
  try {
    const auth = makeAuthClient();
    const page = currentParams().get("page");
    if (page === "consent") await renderConsent(auth);
    else await renderLogin(auth);
  } catch (error) {
    showMessage(error?.message || "The authentication page could not be loaded.", "error");
  }
}

start();
