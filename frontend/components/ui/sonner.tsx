"use client"

import { useSession } from "@/services/session"
import { Toaster as Sonner, type ToasterProps } from "sonner"
import { CircleCheckIcon, InfoIcon, TriangleAlertIcon, OctagonXIcon, Loader2Icon } from "lucide-react"

const Toaster = ({ ...props }: ToasterProps) => {
  const theme = useSession((s) => s.theme)

  return (
    <Sonner
      theme={theme as ToasterProps["theme"]}
      className="toaster group"
      icons={{
        success: (
          <CircleCheckIcon className="size-4" />
        ),
        info: (
          <InfoIcon className="size-4" />
        ),
        warning: (
          <TriangleAlertIcon className="size-4" />
        ),
        error: (
          <OctagonXIcon className="size-4" />
        ),
        loading: (
          <Loader2Icon className="size-4 animate-spin" />
        ),
      }}
      style={
        {
          "--normal-bg": "var(--popover)",
          "--normal-text": "var(--popover-foreground)",
          "--normal-border": "var(--border)",
          "--border-radius": "12px",
          // yopish tugmasi o'ng yuqori burchakda (standart — chapda)
          "--toast-close-button-start": "unset",
          "--toast-close-button-end": "0",
          "--toast-close-button-transform": "translate(35%, -35%)",
        } as React.CSSProperties
      }
      toastOptions={{
        classNames: {
          // Trendora: oq karta + rangli ikonka (to'liq bo'yalgan "richColors" fon o'rniga)
          toast: "cn-toast gap-2.5! px-4! py-3.5! shadow-[var(--shadow-pop)]! text-[13.5px]!",
          title: "font-semibold! leading-snug!",
          description: "text-muted-foreground! text-[12.5px]! leading-snug!",
          icon: "self-start! mt-px!",
          success: "[&_[data-icon]]:text-[var(--status-good)]",
          error: "[&_[data-icon]]:text-[var(--status-bad)]",
          warning: "[&_[data-icon]]:text-[var(--status-mid)]",
          info: "[&_[data-icon]]:text-[var(--color-primary-hex)]",
          loading: "[&_[data-icon]]:text-muted-foreground",
        },
      }}
      {...props}
    />
  )
}

export { Toaster }
