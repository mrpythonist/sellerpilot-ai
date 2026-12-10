import * as React from "react";

// Minimal shadcn/ui style button. The full shadcn/ui component set is
// added as the frontend grows; this component follows the same pattern
// (a single Button component with variant classes) so later components
// match it.
export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "default" | "outline";
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ variant = "default", className = "", ...props }, ref) => {
    const base = "rounded px-4 py-2 text-sm font-medium disabled:opacity-50";
    const style = variant === "outline" ? "border border-slate-300 bg-white" : "bg-brand-600 text-white";
    return <button ref={ref} className={`${base} ${style} ${className}`} {...props} />;
  },
);
Button.displayName = "Button";
