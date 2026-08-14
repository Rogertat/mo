import {
  categoryIdentity,
  groupInteractionsByCategory,
  type InteractionManagementEntry,
} from "@/lib/interaction-management"

function entry(
  partial: Partial<InteractionManagementEntry> &
    Pick<InteractionManagementEntry, "id" | "interaction_key" | "name">
): InteractionManagementEntry {
  return {
    profile_type: "default",
    profile_key: "default",
    category: null,
    category_key: null,
    is_active: true,
    sort_order: 0,
    description: null,
    updated_at: null,
    created_at: null,
    ...partial,
  }
}

describe("interaction-management hierarchy helpers", () => {
  it("derives uncategorized identity when category is missing", () => {
    expect(categoryIdentity({ category: null, category_key: null })).toEqual({
      key: "uncategorized",
      label: "Uncategorized",
    })
  })

  it("groups interactions under Category → Interaction", () => {
    const categories = groupInteractionsByCategory([
      entry({
        id: 1,
        interaction_key: "click_phone",
        name: "Phone",
        category: "Click Interactions",
        category_key: "click",
        sort_order: 2,
        is_active: true,
      }),
      entry({
        id: 2,
        interaction_key: "button_click",
        name: "Button Click",
        category: "Click Interactions",
        category_key: "click",
        sort_order: 1,
        is_active: false,
      }),
      entry({
        id: 3,
        interaction_key: "page_load",
        name: "Page Load",
      }),
    ])

    expect(categories.map((item) => item.category_key)).toEqual(["uncategorized", "click"])
    expect(categories[1].interaction_count).toBe(2)
    expect(categories[1].active_count).toBe(1)
    expect(categories[1].interactions.map((item) => item.interaction_key)).toEqual([
      "button_click",
      "click_phone",
    ])
  })
})
