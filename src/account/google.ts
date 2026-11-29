// Google's own sign-in button (Google Identity Services). Its script is loaded only when someone
// asks to sign in, so opening or using the site tells Google nothing.
const SCRIPT_URL = "https://accounts.google.com/gsi/client";

interface GoogleId {
  initialize(options: {
    client_id: string;
    callback: (response: { credential?: string }) => void;
    ux_mode: "popup";
    auto_select: false;
  }): void;
  renderButton(
    parent: HTMLElement,
    options: { theme: "outline"; size: "large"; text: "signin_with"; shape: "rectangular"; width: number },
  ): void;
}

declare global {
  interface Window {
    google?: { accounts?: { id?: GoogleId } };
  }
}

let loading: Promise<GoogleId> | undefined;

function loadGoogle(): Promise<GoogleId> {
  loading ??= new Promise<GoogleId>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = SCRIPT_URL;
    script.async = true;
    const fail = () => {
      script.remove();
      loading = undefined; // so "Try again" loads it afresh
      reject(new Error("Google's sign-in could not be loaded."));
    };
    script.onload = () => {
      const id = window.google?.accounts?.id;
      if (id) resolve(id);
      else fail();
    };
    script.onerror = fail;
    document.head.append(script);
  });
  return loading;
}

// Google is set up once per page, so its callback goes to whoever showed the button last.
let setUp = false;
let latest: ((credential: string) => void) | undefined;

export async function showGoogleButton(
  parent: HTMLElement,
  clientId: string,
  onCredential: (credential: string) => void,
): Promise<void> {
  const google = await loadGoogle();
  latest = onCredential;
  if (!setUp) {
    google.initialize({
      client_id: clientId,
      callback: ({ credential }) => {
        if (credential) latest?.(credential);
      },
      ux_mode: "popup",
      auto_select: false,
    });
    setUp = true;
  }
  parent.replaceChildren();
  google.renderButton(parent, { theme: "outline", size: "large", text: "signin_with", shape: "rectangular", width: 280 });
}
