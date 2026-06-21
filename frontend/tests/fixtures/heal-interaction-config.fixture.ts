import type { HealInteractionMappingsState } from "@/lib/heal-interaction-config"
import { buildHealInteractionMappingsFromApiPayload } from "@/lib/heal-interaction-config"
import { DEFAULT_HEAL_INTERACTION_MAPPINGS_API } from "@/lib/heal-interaction-defaults"

export { DEFAULT_HEAL_INTERACTION_MAPPINGS_API }

export function defaultHealInteractionMappingsForTests(): HealInteractionMappingsState {
  return buildHealInteractionMappingsFromApiPayload(DEFAULT_HEAL_INTERACTION_MAPPINGS_API)
}
