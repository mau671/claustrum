"use client";

import type { TurnstileProps } from "@marsidev/react-turnstile";

import { lazy, Suspense, useState } from "react";

import { cn } from "@/lib/utils";

const Turnstile = lazy(() =>
  import("@marsidev/react-turnstile").then((module) => ({ default: module.Turnstile })),
);

type TurnstileWidgetProps = {
  siteKey: string;
  options?: TurnstileProps["options"];
  onSuccess?: (token: string) => void;
  onError?: () => void;
  onExpire?: () => void;
  className?: string;
};

/**
 * Layout-stable Turnstile slot for dialogs, drawers and sheets.
 *
 * The widget uses `appearance: "interaction-only"`, so most of the time it is
 * invisible — but while its script/iframe loads it briefly takes up space, and
 * mounting it inside `space-y`/`gap` parents also pops a margin in. Both shift
 * the surrounding content ("salto").
 *
 * This wrapper is always part of the layout and keeps the slot collapsed
 * (`0fr`, clipped) until the widget finishes rendering; it then expands with
 * an animation only if the widget actually has visible height (i.e. a
 * challenge is shown). Token callbacks are forwarded untouched.
 */
export function TurnstileWidget({
  siteKey,
  options,
  onSuccess,
  onError,
  onExpire,
  className,
}: TurnstileWidgetProps) {
  const [widgetReady, setWidgetReady] = useState(false);
  const [hasToken, setHasToken] = useState(false);
  const expanded = widgetReady && !hasToken;

  return (
    <div
      className={cn(
        "grid transition-[grid-template-rows] duration-300 ease-out motion-reduce:transition-none",
        expanded ? "grid-rows-[1fr]" : "grid-rows-[0fr]",
        className,
      )}
      data-slot="turnstile-widget"
      aria-hidden={expanded ? undefined : true}
    >
      <div className="min-h-0 overflow-hidden">
        <Suspense fallback={null}>
          <Turnstile
            siteKey={siteKey}
            options={options}
            onWidgetLoad={() => setWidgetReady(true)}
            onSuccess={(token) => {
              setHasToken(true);
              onSuccess?.(token);
            }}
            onError={() => {
              setHasToken(false);
              onError?.();
            }}
            onExpire={() => {
              setHasToken(false);
              onExpire?.();
            }}
          />
        </Suspense>
      </div>
    </div>
  );
}
