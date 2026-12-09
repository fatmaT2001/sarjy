"use client";

import type { ComponentProps } from "react";
import { useFormStatus } from "react-dom";

/** A form's submit button that dims while the form's server action runs. */
export function SubmitButton(props: ComponentProps<"button">) {
  const { pending } = useFormStatus();
  return <button type="submit" aria-busy={pending} {...props} />;
}
