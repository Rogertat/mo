import type { LucideIcon } from "lucide-react"
import {
  ChevronsUpDown,
  GitBranch,
  Hand,
  ImageIcon,
  Keyboard,
  Layers,
  ListChecks,
  Lock,
  MessageSquare,
  MousePointer2,
  MousePointerClick,
  RefreshCw,
  Shapes,
} from "lucide-react"

/** Shared category icons for Settings Interaction Management and audit wizards. */
export function interactionCategoryIcon(
  categoryKey: string,
  categoryLabel: string
): LucideIcon {
  const haystack = `${categoryKey} ${categoryLabel}`.toLowerCase()
  if (haystack.includes("auth")) return Lock
  if (haystack.includes("click")) return MousePointerClick
  if (haystack.includes("feedback") || haystack.includes("survey")) return MessageSquare
  if (haystack.includes("gesture") || haystack.includes("swipe")) return Hand
  if (haystack.includes("hover")) return MousePointer2
  if (haystack.includes("input") || haystack.includes("form") || haystack.includes("text")) {
    return Keyboard
  }
  if (haystack.includes("media") || haystack.includes("video") || haystack.includes("image")) {
    return ImageIcon
  }
  if (haystack.includes("navigat")) return GitBranch
  if (haystack.includes("lifecycle")) return RefreshCw
  if (haystack.includes("popup") || haystack.includes("overlay") || haystack.includes("modal")) {
    return Layers
  }
  if (haystack.includes("scroll")) return ChevronsUpDown
  if (haystack.includes("select") || haystack.includes("checkbox") || haystack.includes("radio")) {
    return ListChecks
  }
  if (haystack.includes("page")) return RefreshCw
  return Shapes
}
