import { cva } from "class-variance-authority"

export const buttonVariants = cva(
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-md px-4 text-sm font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary disabled:opacity-50 disabled:pointer-events-none [&_svg]:size-4",
  {
    variants: {
      variant: {
        default: "bg-primary text-primary-foreground hover:bg-[#7F1D1D]",
        outline: "border border-border bg-background hover:bg-slate-50",
      },
    },
    defaultVariants: { variant: "default" },
  },
)
