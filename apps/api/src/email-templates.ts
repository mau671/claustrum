type AuthEmailType = "email-verification" | "magic-link" | "reset-password";

interface AuthEmailTemplateInput {
  type: AuthEmailType;
  email: string;
  url: string;
}

interface AuthEmailContent {
  title: string;
  preheader: string;
  heading: string;
  body: string;
  button: string;
  expiry: string;
  ignore: string;
}

const contentByType: Record<AuthEmailType, AuthEmailContent> = {
  "email-verification": {
    title: "Confirma tu correo",
    preheader: "Confirma tu correo para activar tu cuenta de Claustrum.",
    heading: "Confirma tu correo",
    body: "Activa tu cuenta para guardar tus horarios, seguir tu avance académico y consultar las reseñas de tus cursos.",
    button: "Verificar mi correo",
    expiry: "Expira en 24 horas",
    ignore: "si no la creaste, ignóralo",
  },
  "magic-link": {
    title: "Inicia sesión en Claustrum",
    preheader: "Tu enlace de acceso a Claustrum, sin contraseña.",
    heading: "Inicia sesión en Claustrum",
    body: "Usa este enlace para entrar a tu cuenta sin contraseña, está asociado a {{ .Email }}.",
    button: "Iniciar sesión",
    expiry: "Expira en 1 hora",
    ignore: "si no lo pediste, ignóralo",
  },
  "reset-password": {
    title: "Restablece tu contraseña",
    preheader: "Crea una nueva contraseña para tu cuenta de Claustrum.",
    heading: "Restablece tu contraseña",
    body: "Recibimos una solicitud para restablecer la contraseña de {{ .Email }}.",
    button: "Crear nueva contraseña",
    expiry: "Expira en 1 hora",
    ignore: "si no lo pediste, ignóralo",
  },
};

const EMAIL_LOGO_URL = "https://claustrum.maugp.com/logo192.png";

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function renderAuthEmailTemplate({ type, email, url }: AuthEmailTemplateInput): string {
  const content = contentByType[type];
  const safeEmail = escapeHtml(email);
  const safeUrl = escapeHtml(url);

  return `<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  <meta name="supported-color-schemes" content="light">
  <title>${content.title}</title>
  <style>
    body, table, td, a { -webkit-text-size-adjust: 100%; -ms-text-size-adjust: 100%; }
    table, td { mso-table-lspace: 0pt; mso-table-rspace: 0pt; }
    img { -ms-interpolation-mode: bicubic; border: 0; height: auto; line-height: 100%; outline: none; text-decoration: none; }
    body { margin: 0 !important; padding: 0 !important; width: 100% !important; background: #ffffff; }
    a { color: #111111; }
    @media screen and (max-width: 600px) {
      .container { width: 100% !important; max-width: 100% !important; }
      .px { padding-left: 24px !important; padding-right: 24px !important; }
      .button { width: 100% !important; }
      .title { font-size: 24px !important; }
    }
  </style>
</head>
<body style="margin: 0; padding: 0; background: #ffffff; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif; color: #111111;">
  <div style="display: none; max-height: 0; overflow: hidden; opacity: 0; mso-hide: all;">${content.preheader}</div>
  <table role="presentation" width="100%" height="560" cellpadding="0" cellspacing="0" border="0" style="background: #ffffff; height: 560px;">
    <tr>
      <td align="center" valign="middle" height="560" style="padding: 40px 16px; height: 560px;">
        <table role="presentation" class="container" width="440" cellpadding="0" cellspacing="0" border="0" style="width: 440px; max-width: 440px; text-align: center;">
          <tr>
            <td class="px" style="padding: 0 0 28px 0; text-align: center;">
              <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin: 0 auto;">
                <tr>
                  <td style="padding-right: 8px; vertical-align: middle;">
                    <img src="${EMAIL_LOGO_URL}" width="24" height="24" alt="" style="display: block; width: 24px; height: 24px; border: 0;">
                  </td>
                  <td style="vertical-align: middle;">
                    <span style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif; font-size: 14px; font-weight: 600; letter-spacing: -0.01em; color: #111111;">Claustrum</span>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td class="px" style="padding: 0; text-align: center;">
              <h1 class="title" style="margin: 0 0 14px 0; font-size: 26px; line-height: 1.2; font-weight: 600; letter-spacing: -0.02em; color: #111111; text-align: center;">${content.heading}</h1>
              <p style="margin: 0 auto 28px auto; max-width: 380px; font-size: 16px; line-height: 1.65; color: #525252; text-align: center;">${content.body.replaceAll("{{ .Email }}", safeEmail)}</p>
            </td>
          </tr>
          <tr>
            <td class="px" style="padding: 0;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td align="center" style="border-radius: 8px; background: #111111;">
                    <a class="button" href="${safeUrl}" target="_blank" style="display: block; width: 100%; box-sizing: border-box; padding: 15px 24px; border-radius: 8px; background: #111111; color: #ffffff; font-size: 16px; font-weight: 600; line-height: 1.2; text-align: center; text-decoration: none;">${content.button}</a>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td class="px" style="padding: 20px 0 0 0; text-align: center;">
              <p style="margin: 0; font-size: 13px; line-height: 1.5; color: #737373;">${content.expiry} y ${content.ignore}</p>
            </td>
          </tr>
          <tr>
            <td class="px" style="padding: 24px 0 0 0; text-align: center;">
              <p style="margin: 0; font-size: 12px; line-height: 1.5; color: #a3a3a3;">© 2026 Claustrum. Todos los derechos reservados.</p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>`;
}
