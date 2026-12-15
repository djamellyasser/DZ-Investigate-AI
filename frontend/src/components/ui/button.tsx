import { Slot } from "@radix-ui/react-slot"
import type { VariantProps } from "class-variance-authority"
import type { ComponentProps } from "react"

import { buttonVariants } from "./button-variants"
import { cn } from "@/lib/utils"

export function Button({
  className, variant, asChild, ...props
}: ComponentProps<"button"> & VariantProps<typeof buttonVariants> & { asChild?: boolean }) {
  const Component = asChild ? Slot : "button"
  return <Component className={cn(buttonVariants({ variant }), className)} {...props} />
}
