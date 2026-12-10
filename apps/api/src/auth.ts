import { apiKey } from "@better-auth/api-key";
import { betterAuth } from "better-auth";
import { APIError, createAuthMiddleware } from "better-auth/api";
import { magicLink, twoFactor, openAPI, lastLoginMethod, admin } from "better-auth/plugins";
import { Pool } from "pg";

import { renderAuthEmailTemplate } from "./email-templates";
import { ac, roles } from "./lib/auth/permissions";
import {
  isDisposableEmail,
  normalizeEmail,
  refreshInstitutionalDomains,
} from "./lib/email-validation";

export interface AuthEnv {
  DATABASE_URL: string;
  BETTER_AUTH_SECRET: string;
  BETTER_AUTH_URL: string;
  GOOGLE_CLIENT_ID?: string;
  GOOGLE_CLIENT_SECRET?: string;
  RESEND_API_KEY?: string;
  CORS_ORIGINS?: string;
}

type AuthEmailType = "email-verification" | "magic-link" | "reset-password";

async function sendAuthEmail(
  env: AuthEnv,
  payload: { to: string; subject: string; url: string; type: AuthEmailType },
): Promise<void> {
  if (!env.RESEND_API_KEY) {
    throw new Error("RESEND_API_KEY is required to send auth emails");
  }

  const { Resend } = await import("resend");
  const resend = new Resend(env.RESEND_API_KEY);
  const html = renderAuthEmailTemplate({ type: payload.type, email: payload.to, url: payload.url });
  const { error } = await resend.emails.send({
    from: "Claustrum <noreply@maugp.com>",
    to: [payload.to],
    subject: payload.subject,
    html,
    text: `Haz clic en el siguiente enlace para continuar: ${payload.url}`,
    tags: [{ name: "type", value: payload.type }],
  });

  if (error) {
    throw new Error(error.message);
  }
}

function getSocialProviders(env: AuthEnv) {
  if (!env.GOOGLE_CLIENT_ID || !env.GOOGLE_CLIENT_SECRET) return {};
  return {
    google: {
      clientId: env.GOOGLE_CLIENT_ID,
      clientSecret: env.GOOGLE_CLIENT_SECRET,
      prompt: "select_account" as const,
    },
  };
}

function getTrustedOrigins(env: AuthEnv): string[] {
  return [
    env.BETTER_AUTH_URL,
    ...(env.CORS_ORIGINS?.split(",")
      .map((value) => value.trim())
      .filter(Boolean) ?? []),
  ];
}

function getWebOrigin(env: AuthEnv): string {
  const corsOrigin = env.CORS_ORIGINS?.split(",")
    .map((value) => value.trim())
    .find(Boolean);

  return corsOrigin ?? env.BETTER_AUTH_URL;
}

export function createAuth(env: AuthEnv, pool: Pool) {
  const getEmailVerificationState = async (
    email: string,
  ): Promise<"missing" | "unverified" | "verified"> => {
    const { rows } = await pool.query<{ emailVerified: boolean }>(
      `SELECT "emailVerified" FROM better_auth."user" WHERE lower(email) = $1 LIMIT 1`,
      [email],
    );
    const user = rows[0];

    if (!user) return "missing";
    return user.emailVerified ? "verified" : "unverified";
  };

  const auth = betterAuth({
    appName: "Claustrum",
    baseURL: env.BETTER_AUTH_URL,
    secret: env.BETTER_AUTH_SECRET,
    database: pool,
    trustedOrigins: getTrustedOrigins(env),
    hooks: {
      before: createAuthMiddleware(async (ctx) => {
        if (ctx.body && typeof ctx.body === "object" && "email" in ctx.body) {
          if (typeof ctx.body.email === "string") {
            ctx.body.email = normalizeEmail(ctx.body.email);
          }
        }

        if (ctx.path === "/sign-up/email") {
          const email = typeof ctx.body?.email === "string" ? ctx.body.email : "";
          await refreshInstitutionalDomains(pool);
          if (await isDisposableEmail(email)) {
            throw new APIError("BAD_REQUEST", {
              message: "No se permiten correos electrónicos temporales o desechables.",
            });
          }

          const name = typeof ctx.body?.name === "string" ? ctx.body.name.trim() : "";
          if (!name || name.length < 2) {
            throw new APIError("BAD_REQUEST", {
              message: "Debes ingresar tu nombre completo (mínimo 2 caracteres).",
            });
          }
        }
      }),
    },
    emailAndPassword: {
      enabled: true,
      requireEmailVerification: true,
      customSyntheticUser: ({ coreFields, additionalFields, id }) => ({
        ...coreFields,
        role: "user",
        banned: false,
        banReason: null,
        banExpires: null,
        ...additionalFields,
        id,
      }),
      password: {
        hash: async (password) => {
          const bcrypt = (await import("bcryptjs")).default;
          return bcrypt.hash(password, 10);
        },
        verify: async ({ hash, password }) => {
          const bcrypt = (await import("bcryptjs")).default;
          return bcrypt.compare(password, hash);
        },
      },
      sendResetPassword: async ({ user, url }) => {
        await sendAuthEmail(env, {
          to: user.email,
          subject: "Restablece tu contraseña en Claustrum",
          url,
          type: "reset-password",
        });
      },
    },
    emailVerification: {
      sendOnSignUp: true,
      sendOnSignIn: true,
      autoSignInAfterVerification: true,
      sendVerificationEmail: async ({ user, url }) => {
        const verificationUrl = new URL(url);
        const callbackURL = verificationUrl.searchParams.get("callbackURL");

        // Password sign-in does not set a callbackURL, so the default is "/".
        // Point it to the app so verification does not route through the landing page.
        if (!callbackURL || callbackURL === "/") {
          verificationUrl.searchParams.set("callbackURL", `${getWebOrigin(env)}/schedule`);
        }

        await sendAuthEmail(env, {
          to: user.email,
          subject: "Confirma tu correo para activar tu cuenta en Claustrum",
          url: verificationUrl.toString(),
          type: "email-verification",
        });
      },
    },
    socialProviders: getSocialProviders(env),
    databaseHooks: {
      user: {
        create: {
          after: async (user) => {
            try {
              const email = typeof user.email === "string" ? user.email.trim().toLowerCase() : "";
              const domain = email.split("@")[1];
              if (!domain) return;
              const domainRows = await pool.query<{ university_id: string | number }>(
                `SELECT university_id
                 FROM public.university_email_domain
                 WHERE domain = $1 AND is_active = TRUE
                 LIMIT 1`,
                [domain],
              );
              const universityId = domainRows.rows[0]?.university_id;
              if (universityId === undefined) return;
              await pool.query(
                `INSERT INTO public.user_university (user_id, university_id, main)
                 SELECT $1::uuid, $2::bigint, NOT EXISTS (
                   SELECT 1 FROM public.user_university
                   WHERE user_id = $1::uuid AND main = TRUE AND is_active = TRUE
                 )
                 ON CONFLICT (user_id, university_id) DO NOTHING`,
                [user.id, universityId],
              );
            } catch (error) {
              console.warn("Failed to infer university affiliation from email domain:", error);
            }
          },
        },
      },
    },
    user: {
      additionalFields: {
        userMetadata: { type: "json", required: false, input: false },
        appMetadata: { type: "json", required: false, input: false },
        invitedAt: { type: "date", required: false, input: false },
        lastSignInAt: { type: "date", required: false, input: false },
      },
    },
    session: {
      cookieCache: {
        enabled: true,
        maxAge: 5 * 60,
      },
    },
    advanced: {
      useSecureCookies: env.BETTER_AUTH_URL.startsWith("https://"),
      ipAddress: {
        ipAddressHeaders: ["cf-connecting-ip", "x-real-ip", "x-forwarded-for"],
      },
      database: {
        generateId: "uuid",
        joins: true,
        validateSchema: false,
      },
    },
    plugins: [
      openAPI(),
      lastLoginMethod({
        storeInDatabase: true,
        customResolveMethod: (ctx) => {
          if (ctx.path === "/magic-link/verify") {
            return "magic-link";
          }
          return null;
        },
      }),
      magicLink({
        disableSignUp: true,
        expiresIn: 600,
        sendMagicLink: async ({ email, url }) => {
          const state = await getEmailVerificationState(email);

          // Unknown emails receive no message to avoid account enumeration.
          if (state === "missing") return;

          // Magic links must not be used to promote unverified accounts:
          // Better Auth revokes the pre-existing password in that case.
          // Send the verification email instead so the password is kept.
          if (state === "unverified") {
            await auth.api.sendVerificationEmail({
              body: {
                email,
                callbackURL: `${getWebOrigin(env)}/schedule`,
              },
            });
            return;
          }

          await sendAuthEmail(env, {
            to: email,
            subject: "Tu enlace para iniciar sesión en Claustrum",
            url,
            type: "magic-link",
          });
        },
      }),
      twoFactor({
        issuer: "Claustrum",
        allowPasswordless: true,
      }),
      admin({
        ac,
        roles,
        defaultRole: "user",
      }),
      apiKey({
        references: "user",
        enableMetadata: true,
        enableSessionForAPIKeys: false,
        defaultPrefix: "clsk_",
        rateLimit: {
          enabled: true,
          timeWindow: 60_000,
          maxRequests: 120,
        },
      }),
    ],
  });

  return auth;
}
