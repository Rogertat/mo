# UI Design System Documentation

> Complete design system reference for Tag Governance project - including colors, typography, spacing, components, and CTA structures.

---

## Table of Contents

1. [Color Palette](#1-color-palette)
2. [Typography](#2-typography)
3. [Spacing System](#3-spacing-system)
4. [Border Radius](#4-border-radius)
5. [Shadows & Elevation](#5-shadows--elevation)
6. [Z-Index Scale](#6-z-index-scale)
7. [Animation Durations](#7-animation-durations)
8. [Button/CTA Structure](#8-buttoncta-structure)
9. [Card Components](#9-card-components)
10. [Input Fields](#10-input-fields)
11. [Badges & Tags](#11-badges--tags)
12. [Alerts & Notifications](#12-alerts--notifications)
13. [Tables](#13-tables)
14. [Avatars](#14-avatars)
15. [Progress Bars](#15-progress-bars)
16. [Tabs](#16-tabs)
17. [CSS Variables Reference](#17-css-variables-reference)

---

## 1. Color Palette

### Primary/Brand Colors

| Token | CSS Variable | Hex | Usage |
|-------|-------------|-----|-------|
| Primary Green | `--primary` | `#249E5E` | Main brand color, primary buttons, active states |
| Primary 50 | `--primary-50` | `#E8F7F8` | Light backgrounds, hover tints |
| Primary 200 | `--primary-200` | `#9DDBC0` | Hover tints, light fills |
| Primary 600 | `--primary-600` | `#1E8A51` | Button hover state |
| Primary 700 | `--primary-700` | `#177042` | Button active/pressed state |
| Secondary Blue | `--secondary` | `#2a3289` | Secondary actions, info states |

### Neutral/Gray Scale

| Token | CSS Variable | Hex | Usage |
|-------|-------------|-----|-------|
| Gray 50 | `--gray-50` | `#F9FAFB` | Page background |
| Gray 100 | `--gray-100` | `#F3F4F6` | Card alt backgrounds, subtle fills |
| Gray 200 | `--gray-200` | `#E5E7EB` | Borders, dividers |
| Gray 300 | `--gray-300` | `#D1D5DB` | Disabled borders |
| Gray 400 | `--gray-400` | `#9CA3AF` | Placeholder text |
| Gray 500 | `--gray-500` | `#6B7280` | Secondary text |
| Gray 600 | `--gray-600` | `#4B5563` | Muted text |
| Gray 700 | `--gray-700` | `#374151` | Body text |
| Gray 800 | `--gray-800` | `#1F2937` | Headings |
| Gray 900 | `--gray-900` | `#111827` | Primary text |

### Semantic Colors

| Token | CSS Variable | Hex | Usage |
|-------|-------------|-----|-------|
| Success Light | `--success-light` | `#DCFCE7` | Success backgrounds, light fills |
| Success | `--success` | `#249E5E` | Success states (same as primary) |
| Warning Light | `--warning-light` | `#FEF3C7` | Warning backgrounds, light fills |
| Warning | `--warning` | `#ff8c00` | Warning states |
| Danger Light | `--danger-light` | `#FEE2E2` | Error backgrounds, light fills |
| Danger | `--danger` | `#DC2626` | Error states, destructive actions |
| Info Light | `--info-light` | `#DBEAFE` | Info backgrounds, light fills |
| Info | `--info` | `#2a3289` | Information states (same as secondary) |

### Surface Colors

| Token | CSS Variable | Hex | Usage |
|-------|-------------|-----|-------|
| White | `--white` | `#FFFFFF` | Card/modal backgrounds |
| Page BG | `--page-bg` | `#F9FAFB` | App page background |
| Card Alt | `--card-alt` | `#F3F4F6` | Alternate card surface |
| Border | `--border` | `#E5E7EB` | Default border color |

### Gradients

| Token | CSS Variable | Value | Usage |
|-------|-------------|-------|-------|
| Gradient Primary | `--gradient-primary` | `linear-gradient(135deg, #249e5e 0%, #2a3289 100%)` | Primary gradient backgrounds |
| Gradient Secondary | `--gradient-secondary` | `linear-gradient(135deg, #2a3289 0%, #8a8fdb 100%)` | Secondary gradient backgrounds |
| Gradient Success | `--gradient-success` | `linear-gradient(135deg, #249e5e 0%, #95dbb8 100%)` | Success gradient backgrounds |
| Gradient Warning | `--gradient-warning` | `linear-gradient(135deg, #ff8c00 0%, #ffb347 100%)` | Warning gradient backgrounds |
| Gradient Danger | `--gradient-danger` | `linear-gradient(135deg, #ff0022 0%, #ff6568 100%)` | Danger gradient backgrounds |
| Gradient Info | `--gradient-info` | `linear-gradient(135deg, #2a3289 0%, #8a8fdb 100%)` | Info gradient backgrounds |

### Chart Colors

| Token | CSS Variable | Hex (Light) | Hex (Dark) | Usage |
|-------|-------------|-------------|------------|-------|
| Chart 1 | `--chart-1` | `#8a8fdb` | `#92c5ff` | Primary chart color |
| Chart 2 | `--chart-2` | `#b2b6f0` | `#3a81f6` | Secondary chart color |
| Chart 3 | `--chart-3` | `#95dbb8` | `#2563ef` | Tertiary chart color |
| Chart 4 | `--chart-4` | `#b7f0d3` | `#1a4eda` | Quaternary chart color |
| Chart 5 | `--chart-5` | `#d5f6e5` | `#1f3fad` | Quinary chart color |

### Sidebar Colors

| Token | CSS Variable | Hex (Light) | Hex (Dark) | Usage |
|-------|-------------|-------------|------------|-------|
| Sidebar | `--sidebar` | `#fafafa` | `#19191a` | Sidebar background |
| Sidebar Foreground | `--sidebar-foreground` | `#19191a` | `#fafafa` | Sidebar text color |
| Sidebar Primary | `--sidebar-primary` | `#19191a` | `#1447e6` | Sidebar primary accent |
| Sidebar Primary Foreground | `--sidebar-primary-foreground` | `#fafafa` | `#fafafa` | Sidebar primary text |
| Sidebar Accent | `--sidebar-accent` | `#f5f5f5` | `#262626` | Sidebar accent background |
| Sidebar Accent Foreground | `--sidebar-accent-foreground` | `#19191a` | `#fafafa` | Sidebar accent text |
| Sidebar Border | `--sidebar-border` | `#e5e5e5` | `#282828` | Sidebar border color |
| Sidebar Ring | `--sidebar-ring` | `#a1a1a1` | `#525252` | Sidebar focus ring |

### Text Color Utilities

| Token | Hex | Usage |
|-------|-----|-------|
| `text-primary` | `#111827` | Default body text |
| `text-heading` | `#374151` | Headings |
| `text-secondary` | `#6B7280` | Secondary / subtext |
| `text-muted` | `#9CA3AF` | Muted / placeholder |
| `text-disabled` | `#D1D5DB` | Disabled text |
| `text-brand` | `#249E5E` | Brand-colored text |
| `text-danger` | `#DC2626` | Error text |
| `text-warning` | `#ff8c00` | Warning text |
| `text-info` | `#2a3289` | Info text |

---

## 2. Typography

### Font Family

**Primary Font:** Inter  
**Fallback:** `-apple-system, BlinkMacSystemFont, sans-serif`

```css
font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
```

### Type Scale

| Role | Size | Weight | Line Height | CSS Variable | Usage |
|------|------|--------|-------------|--------------|-------|
| Display | 32px | 700 | 1.25 | `--text-display` | Hero sections, onboarding headers |
| H1 | 24px | 600 | 1.35 | `--text-h1` | Main page titles (one per screen) |
| H2 | 20px | 600 | 1.4 | `--text-h2` | Section headers, modal titles |
| H3 | 18px | 600 | 1.4 | `--text-h3` | Card titles, panel headers |
| H4 | 16px | 600 | 1.5 | `--text-h4` | Widget titles, sidebar headers |
| Body LG | 15px | 400 | 1.6 | `--text-body-lg` | Lead paragraphs, empty states |
| Body MD | 14px | 400 | 1.6 | `--text-body-md` | Default body text, form values |
| Body SM | 13px | 400 | 1.5 | `--text-body-sm` | Secondary content, table data |
| Caption | 12px | 400 | 1.4 | `--text-caption` | Timestamps, helper text |
| Label | 12px | 600 | 1.4 | `--text-label` | Form labels, table headers |
| Micro | 11px | 600 | 1.4 | `--text-micro` | Status badges, tags |

### Font Weights

| Name | Value | CSS |
|------|-------|-----|
| Light | 300 | `font-weight: 300` |
| Regular | 400 | `font-weight: 400` |
| Medium | 500 | `font-weight: 500` |
| SemiBold | 600 | `font-weight: 600` |
| Bold | 700 | `font-weight: 700` |
| ExtraBold | 800 | `font-weight: 800` |

### Letter Spacing

| Token | CSS Variable | Value | Usage |
|-------|-------------|-------|-------|
| Tight | `--letter-spacing-tight` | `-0.025em` | Headings, display text |
| Normal | `--letter-spacing-normal` | `0em` | Body text, default |
| Wide | `--letter-spacing-wide` | `0.025em` | Uppercase labels |
| Wider | `--letter-spacing-wider` | `0.05em` | Small uppercase text |
| Widest | `--letter-spacing-widest` | `0.1em` | Overline text, labels |

---

## 3. Spacing System

**Base Unit:** 4px

| Token | Value | CSS Variable | Usage |
|-------|-------|-------------|-------|
| space-1 | 4px | `--space-1` | Icon-to-text gap, tight inline spacing |
| space-2 | 8px | `--space-2` | Input inner padding, badge padding, row gap |
| space-3 | 12px | `--space-3` | Small component padding, button vertical padding |
| space-4 | 16px | `--space-4` | Button horizontal padding, list row padding |
| space-5 | 20px | `--space-5` | Card inner padding (compact) |
| space-6 | 24px | `--space-6` | Card inner padding (default), section gap |
| space-7 | 28px | `--space-7` | Modal padding, form group gap |
| space-8 | 32px | `--space-8` | Section internal spacing |
| space-9 | 36px | `--space-9` | Large card padding, drawer inner gap |
| space-10 | 40px | `--space-10` | Page horizontal padding |
| space-11 | 44px | `--space-11` | Feature section top spacing |
| space-12 | 48px | `--space-12` | Between page sections |

---

## 4. Border Radius

| Token | Value | CSS Variable | Usage |
|-------|-------|-------------|-------|
| radius-sm | 4px | `--radius-sm` | Badges, tags, small chips |
| radius-md | 6px | `--radius-md` | Buttons, inputs, small cards |
| radius-lg | 12px | `--radius-lg` | Cards, modals, panels |
| radius-xl | 16px | `--radius-xl` | Large cards, drawers |
| radius-2xl | 24px | `--radius-2xl` | Feature sections, hero blocks |
| radius-full | 9999px | `--radius-full` | Pills, avatars, toggles |

---

## 5. Shadows & Elevation

| Token | Value | CSS Variable | Usage |
|-------|-------|-------------|-------|
| shadow-sm | `0 1px 2px rgba(0,0,0,0.05)` | `--shadow-sm` | Subtle lift — inputs, badges |
| shadow-md | `0 1px 3px rgba(0,0,0,0.08), 0 1px 2px rgba(0,0,0,0.04)` | `--shadow-md` | Cards, dropdowns |
| shadow-lg | `0 4px 16px rgba(0,0,0,0.08), 0 2px 6px rgba(0,0,0,0.04)` | `--shadow-lg` | Modals, popovers |
| shadow-xl | `0 8px 32px rgba(0,0,0,0.10), 0 4px 12px rgba(0,0,0,0.06)` | `--shadow-xl` | Drawers, overlays |
| shadow-brand | `0 4px 16px rgba(36,158,94,0.25)` | `--shadow-brand` | Brand-accented elements |
| shadow-card-hover | `0 8px 24px rgba(36,158,94,0.12)` | Custom | Card hover state |

---

## 6. Z-Index Scale

| Token | CSS Variable | Value | Usage |
|-------|-------------|-------|-------|
| Dropdown | `--z-dropdown` | 1000 | Dropdown menus |
| Sticky | `--z-sticky` | 1020 | Sticky headers/footers |
| Fixed | `--z-fixed` | 1030 | Fixed position elements |
| Modal Backdrop | `--z-modal-backdrop` | 1040 | Modal overlay |
| Modal | `--z-modal` | 1050 | Modal dialogs |
| Popover | `--z-popover` | 1060 | Popover components |
| Tooltip | `--z-tooltip` | 1070 | Tooltip components |
| Toast | `--z-toast` | 1080 | Toast notifications |

---

## 7. Animation Durations

| Token | CSS Variable | Value | Usage |
|-------|-------------|-------|-------|
| Fast | `--animation-duration-fast` | 150ms | Quick transitions, hover states |
| Normal | `--animation-duration-normal` | 300ms | Standard transitions |
| Slow | `--animation-duration-slow` | 500ms | Complex animations |
| Slower | `--animation-duration-slower` | 700ms | Extended animations |

---

## 8. Button/CTA Structure

### Button Variants

#### Primary Button (Main CTA)

```css
Background:    #249E5E (--primary)
Text:          #FFFFFF
Border:        none
Border Radius: 6px (--radius-md)
Font:          14px / 600 (--text-body-md)
Padding:       10px 16px
Height:        36px (default)
Hover bg:      #1E8A51 (--primary-600)
Active bg:     #177042 (--primary-700)
Focus:         2px solid #249E5E outline, 2px offset
```

**Usage:** Main actions like "Create New", "Save Changes", "Submit"

#### Secondary Button

```css
Background:    transparent
Text:          #249E5E (--primary)
Border:        1.5px solid #249E5E (--primary)
Border Radius: 6px (--radius-md)
Font:          14px / 600 (--text-body-md)
Padding:       10px 16px
Hover bg:      #E8F7F8 (--primary-50)
Focus:         2px solid #249E5E outline, 2px offset
```

**Usage:** Secondary actions like "Refresh", "Manage Instances", "View Docs"

#### Neutral Button

```css
Background:    #FFFFFF (--white)
Text:          #374151 (--gray-700)
Border:        1px solid #E5E7EB (--border)
Border Radius: 6px (--radius-md)
Font:          14px / 400 (--text-body-md)
Padding:       10px 16px
Hover bg:      #F9FAFB (--gray-50)
Focus:         2px solid #249E5E outline, 2px offset
```

**Usage:** Tertiary actions like "Cancel", "Export", "Filter"

#### Ghost Button

```css
Background:    transparent
Text:          #374151 (--gray-700)
Border:        none
Border Radius: 6px (--radius-md)
Font:          14px / 400 (--text-body-md)
Padding:       10px 16px
Hover bg:      #F3F4F6 (--gray-100)
Focus:         2px solid #249E5E outline, 2px offset
```

**Usage:** Low-priority actions like "Dismiss", "Reset"

#### Danger Button

```css
Background:    #DC2626 (--danger)
Text:          #FFFFFF
Border:        none
Border Radius: 6px (--radius-md)
Font:          14px / 600 (--text-body-md)
Padding:       10px 16px
Hover bg:      #B91C1C
Active bg:     #991B1B
Focus:         2px solid #DC2626 outline, 2px offset
```

**Usage:** Destructive actions like "Delete", "Remove Instance"

#### Success Button

```css
Background:    Gradient (--gradient-success)
Text:          #FFFFFF
Border:        none
Border Radius: 6px (--radius-md)
Font:          14px / 600 (--text-body-md)
Padding:       10px 16px
Hover:         Opacity 0.95, transform translateY(-1px)
```

**Usage:** Success actions like "Approve", "Complete"

#### Warning Button

```css
Background:    Gradient (--gradient-warning)
Text:          #FFFFFF
Border:        none
Border Radius: 6px (--radius-md)
Font:          14px / 600 (--text-body-md)
Padding:       10px 16px
Hover:         Opacity 0.95, transform translateY(-1px)
```

**Usage:** Warning actions like "Review", "Pending"

#### Info Button

```css
Background:    Gradient (--gradient-info)
Text:          #FFFFFF
Border:        none
Border Radius: 6px (--radius-md)
Font:          14px / 600 (--text-body-md)
Padding:       10px 16px
Hover:         Opacity 0.95, transform translateY(-1px)
```

**Usage:** Informational actions like "Learn More", "View Details"

#### Link Button

```css
Background:    transparent
Text:          #249E5E (--primary)
Border:        none
Font:          14px / 400 (--text-body-md)
Padding:       0
Hover:         text-decoration underline
Focus:         2px solid #249E5E outline, 2px offset
```

**Usage:** Inline navigation links like "Manage Credentials", "View Recent Logs"

### Button Sizes

| Size | Height | Padding H | Padding V | Font Size |
|------|--------|-----------|-----------|-----------|
| XSmall | 28px | 10px | 6px | 12px |
| Small | 32px | 12px | 8px | 13px |
| Medium | 36px | 16px | 10px | 14px |
| Large | 40px | 20px | 12px | 15px |

### Button States

| State | Behavior |
|-------|----------|
| Default | Base appearance as specified above |
| Hover | Primary → `#1E8A51`, Others → subtle background tint |
| Active | Primary → `#177042`, Scale `0.98` |
| Focus | Outline ring: `2px solid #249E5E`, Offset `2px` |
| Disabled | Opacity `0.5`, Cursor `not-allowed` |
| Loading | Spinner icon shown, pointer events disabled |

### Icon Rules for Buttons

- **Left icon:** icon + `8px gap` + label (e.g., `+ Create New`, `⟳ Refresh`)
- **Right icon:** label + `8px gap` + icon (e.g., `Actions ▾`, `View Docs ↗`)
- **Icon size:** `14–16px`, vertically centered with label text
- **Gap:** `8px` (`--space-2`)

### Icon-Only Buttons

```
Shape:         Square
Border Radius: 6px (--radius-md)
Variants:      Primary, Secondary, Neutral, Danger
```

| Size | Dimensions |
|------|-----------|
| XSmall | 28 × 28px |
| Small | 32 × 32px |
| Medium | 36 × 36px |
| Large | 40 × 40px |

---

## 9. Card Components

### Default Card State

```css
Background:    #FFFFFF (--white)
Border:        1px solid #E5E7EB (--border)
Border Radius: 12px (--radius-lg)
Padding:       20px (--space-5)
Shadow:        --shadow-md
```

### Card Hover State

```css
Border:        1px solid rgba(36,158,94,0.4) (--primary with 40% opacity)
Shadow:        0 8px 24px rgba(36,158,94,0.12) (--shadow-card-hover)
Transform:     translateY(-2px)
Accent bar:    3px top border in #249E5E (--primary)
Transition:    all 0.2s ease
```

### Stat/Metric Cards

- Show: label, large number, trend indicator (↑ / badge)
- Icon top-right, muted gray
- Hover: green accent border + shadow lift

---

## 10. Input Fields

### Text Input

```css
Height:        36px
Border:        1px solid #E5E7EB (--border)
Border Radius: 6px (--radius-md)
Padding:       8px 12px
Font Size:     14px (--text-body-md)
Background:    #FFFFFF (--white)
Placeholder:   #9CA3AF (--gray-400)
```

### Input States

| State | Border Color | Notes |
|-------|-------------|-------|
| Default | `#E5E7EB` (--border) | Placeholder color: `--gray-400` |
| Focus | `#249E5E` (--primary) | Outline ring: `rgba(36,158,94,0.15)` |
| Error | `#DC2626` (--danger) | Helper text in `--danger`, error icon shown |
| Disabled | `#E5E7EB` (--border) | Background: `--gray-50`, cursor `not-allowed` |

### Textarea

```css
Min Height:    100px
Border:        1px solid #E5E7EB (--border)
Border Radius: 6px (--radius-md)
Padding:       8px 12px
Font Size:     14px (--text-body-md)
Resize:        vertical
```

### Select/Dropdown

```css
Height:        36px
Border:        1px solid #E5E7EB (--border)
Border Radius: 6px (--radius-md)
Padding:       8px 12px
Chevron icon:  right-aligned
Focus:         Border #249E5E, ring rgba(36,158,94,0.15)
```

### Checkbox

```css
Size:          16×16px (h-4 w-4)
Border:        2px solid #D1D5DB (--gray-300)
Border Radius: 0 (square)
Background:    #FFFFFF (--white)
```

**States:**
- **Unchecked:** Border `#D1D5DB`, white background
- **Checked:** Background `#249E5E` (--primary), white checkmark icon
- **Indeterminate:** Background `#249E5E` (--primary), white dash icon
- **Disabled:** Opacity `0.5`, cursor `not-allowed`
- **Focus:** Ring `2px solid #249E5E`, offset `2px`

### Radio Button

```css
Size:          16×16px circle
Border:        1px solid #D1D5DB (--gray-300)
Background:    #FFFFFF (--white)
```

**States:**
- **Unselected:** Border `#D1D5DB`, white background
- **Selected:** Border `#249E5E` (--primary), inner filled dot `#249E5E`
- **Disabled:** Opacity `0.5`, cursor `not-allowed`
- **Focus:** Ring `2px solid #249E5E`, offset `2px`

### Toggle / Switch

| Size | Width | Height | Thumb Size |
|------|-------|--------|------------|
| Small | 32px | 18px | 14×14px |
| Medium | 44px | 24px | 20×20px |

```css
Border Radius: 9999px (--radius-full)
Transition:    all 0.2s ease
```

**States:**
- **Off:** Background `#D1D5DB` (--gray-300)
- **On:** Background `#249E5E` (--primary)
- **Thumb:** White circle, transitions smoothly
- **Disabled:** Opacity `0.5`, cursor `not-allowed`
- **Focus:** Ring `2px solid #249E5E`, offset `2px`

### Form Layout Rules

- **Label:** Above input, font `--text-label` (12px/600), color `--gray-600`
- **Vertical gap:** Between form groups `--space-7` (28px)
- **Two-column layout:** For name fields (first/last name)
- **Single column:** For email, notes, long text fields
- **Helper text:** `--text-caption` (12px), color `--gray-500` (--text-muted)
- **Error text:** `--text-caption` (12px), color `--danger` (#DC2626)

---

## 11. Badges & Tags

### Status Badges

| Variant | Background | Text Color | Icon |
|---------|-----------|-----------|------|
| Completed | `--success-light` | `--success` | ✓ circle |
| Pending | `--warning-light` | `--warning` | ⏱ circle |
| Failed | `--danger-light` | `--danger` | ✕ circle |
| Running | `--info-light` | `--info` | ↻ circle |
| Inactive | `--gray-100` | `--gray-500` | ○ circle |
| Active | `--success-light` | `--success` | ⚡ |

**Anatomy:**
```css
Height:        Varies by size
Padding:       4px 8px (--space-1 --space-2)
Border Radius: 9999px (--radius-full)
Font:          --text-micro (11px/600) or --text-label (12px/600)
```

### Badge Sizes

| Size | Font Size | Padding |
|------|-----------|---------|
| Small | 11px | 2px 6px |
| Medium | 12px | 4px 8px |
| Large | 13px | 6px 10px |

### Dot Indicators (Inline)

- **Online:** Green dot `--success` (#249E5E)
- **Syncing:** Yellow dot `--warning` (#ff8c00)
- **Offline:** Red dot `--danger` (#DC2626)
- **Unknown:** Gray dot `--gray-400` (#9CA3AF)

### Role Badges (Square)

| Role | Background | Text |
|------|-----------|------|
| Admin | `--primary-50` | `--primary` |
| Editor | `--info-light` | `--info` |
| Viewer | `--gray-100` | `--gray-600` |

### Tags

```css
Background:    --gray-100 (#F3F4F6)
Border:        1px solid --border (#E5E7EB)
Border Radius: --radius-sm (4px)
Padding:       4px 8px (--space-1 --space-2)
Font:          --text-body-sm (13px/400)
```

- **Removable tags:** Include × icon on right, hover lightens background

---

## 12. Alerts & Notifications

### Alert Cards (Banner)

| Variant | Background | Icon Color | Title Color |
|---------|-----------|-----------|------------|
| Success | `--success-light` | `--success` | `--gray-900` |
| Error | `--danger-light` | `--danger` | `--gray-900` |
| Warning | `--warning-light` | `--warning` | `--gray-900` |
| Default | `--gray-100` | `--gray-500` | `--gray-900` |
| Info | `--info-light` | `--info` | `--gray-900` |

**Anatomy:**
```css
Border Radius: --radius-lg (12px)
Padding:       12px 16px (--space-3 --space-4)
Icon:          Left-aligned, 20×20px circle with icon inside
Dismiss (×):   Top-right, optional
```

### Inline Alerts (No Dismiss)

- Same color system as alert cards
- No × button
- Used for: changes saved, action required, unsaved changes, update available

### Toast Notifications

```css
Width:         ~320px
Background:    --white (#FFFFFF)
Border:        1px solid --border (#E5E7EB)
Border Radius: --radius-lg (12px)
Shadow:        --shadow-lg
Padding:       12px 16px (--space-3 --space-4)
Position:      Bottom-right or Top-right fixed
Z-Index:       --z-toast (1080)
```

- Icon left (20px circle), title text, × dismiss right
- Same variant colors as alert cards

---

## 13. Tables

### Basic Table

```css
Header:        font --text-label (12px/600), color --gray-600
               Background: --gray-50, border-bottom: 1px solid --border
Row:           height 48px, border-bottom: 1px solid --border
Row Hover:     background --gray-50
Cell padding:  12px 16px (--space-3 --space-4)
Font:          --text-body-md (14px/400)
```

### Table Wrapper

```css
Background:    --white (#FFFFFF)
Border:        1px solid --border (#E5E7EB)
Border Radius: --radius-lg (12px)
Overflow:      hidden
Shadow:        --shadow-md
```

### Sortable Table

- Header bar: title + count badge + Search input + Filter button + Export button
- Sortable columns: up/down arrow icons on headers
- Avatar initials for user rows (2-letter, bg `--primary-50`, text `--primary`)
- Actions column: edit (✏), external link (↗), delete (🗑) icons

### Selectable Rows Table

- Checkbox in first column
- Select-all checkbox in header
- Count text at bottom: `N items total`

### Empty State

```css
Icon:          Large muted icon centered (48px, color --gray-300)
Title:         --text-h3 (18px/600), color --gray-800
Description:   --text-body-md (14px/400), color --gray-500
CTA Button:    Primary button centered below
```

### Pagination

```css
Button size:   32×32px
Active page:   bg --primary, text white
Inactive:      bg white, border --border
Chevron:       Next arrow in --gray-400
```

---

## 14. Avatars

### Sizes

| Size | Dimensions |
|------|-----------|
| XS | 20×20px |
| SM | 24×24px |
| MD | 32×32px |
| LG | 40×40px |
| XL | 48×48px |

**Style:**
```css
Background:    --primary-50 (#E8F7F8)
Text:          --primary (#249E5E), --text-label weight (600)
Border Radius: --radius-full (9999px)
Font:          2-letter initials, uppercase
```

### Status Dots

- Position: bottom-right of avatar
- Online: `--success` green (#249E5E)
- Pending/Away: `--warning` yellow (#ff8c00)
- Offline: `--gray-300` (#D1D5DB)

### Avatar Group

- Overlap: `-8px` margin-left after first
- Overflow badge: `+N` count in same avatar style

---

## 15. Progress Bars

```css
Height:        6px
Border Radius: --radius-full (9999px)
Background:    --gray-200 (#E5E7EB) (track)
```

| Fill Color | Threshold | Usage |
|-----------|-----------|-------|
| `--success` (green) | 0–50% | Healthy range |
| `--warning` (amber) | 51–80% | Caution range |
| `--danger` (red) | 81–100% | Critical range |

- Label: left-aligned text (`--text-body-sm` 13px)
- Percentage: right-aligned, color matches fill

---

## 16. Tabs

```css
Tab height:      40px
Tab padding:      10px 16px (--space-3 --space-4)
Font:            --text-body-md (14px/400)
Active font:     600, color --primary
Active indicator: 2px bottom border, color --primary
Inactive:        color --gray-500 (--text-secondary)
Hover:           color --gray-700 (--text-heading)
Divider:         1px solid --border below tab row
Icon:            16px, left of label, same color as text
```

---

## 17. CSS Variables Reference

### Complete CSS Variables

```css
:root {
  /* ── Brand / Primary ── */
  --primary-50:  #E8F7F8;
  --primary-200: #9DDBC0;
  --primary:     #249E5E;
  --primary-600: #1E8A51;
  --primary-700: #177042;
  --secondary:   #2a3289;

  /* ── Neutral / Grey ── */
  --gray-50:  #F9FAFB;
  --gray-100: #F3F4F6;
  --gray-200: #E5E7EB;
  --gray-300: #D1D5DB;
  --gray-400: #9CA3AF;
  --gray-500: #6B7280;
  --gray-600: #4B5563;
  --gray-700: #374151;
  --gray-800: #1F2937;
  --gray-900: #111827;

  /* ── Semantic ── */
  --success-light: #DCFCE7;
  --success:       #249E5E;
  --warning-light: #FEF3C7;
  --warning:       #ff8c00;
  --danger-light:  #FEE2E2;
  --danger:        #DC2626;
  --info-light:    #DBEAFE;
  --info:          #2a3289;

  /* ── Gradients ── */
  --gradient-primary: linear-gradient(135deg, #249e5e 0%, #2a3289 100%);
  --gradient-secondary: linear-gradient(135deg, #2a3289 0%, #8a8fdb 100%);
  --gradient-success: linear-gradient(135deg, #249e5e 0%, #95dbb8 100%);
  --gradient-warning: linear-gradient(135deg, #ff8c00 0%, #ffb347 100%);
  --gradient-danger: linear-gradient(135deg, #ff0022 0%, #ff6568 100%);
  --gradient-info: linear-gradient(135deg, #2a3289 0%, #8a8fdb 100%);

  /* ── Chart Colors ── */
  --chart-1: #8a8fdb;
  --chart-2: #b2b6f0;
  --chart-3: #95dbb8;
  --chart-4: #b7f0d3;
  --chart-5: #d5f6e5;

  /* ── Sidebar Colors ── */
  --sidebar: #fafafa;
  --sidebar-foreground: #19191a;
  --sidebar-primary: #19191a;
  --sidebar-primary-foreground: #fafafa;
  --sidebar-accent: #f5f5f5;
  --sidebar-accent-foreground: #19191a;
  --sidebar-border: #e5e5e5;
  --sidebar-ring: #a1a1a1;

  /* ── Surface ── */
  --white:    #FFFFFF;
  --page-bg:  #F9FAFB;
  --card-alt: #F3F4F6;
  --border:   #E5E7EB;

  /* ── Typography ── */
  --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;

  --text-display: 32px;
  --text-h1:      24px;
  --text-h2:      20px;
  --text-h3:      18px;
  --text-h4:      16px;
  --text-body-lg: 15px;
  --text-body-md: 14px;
  --text-body-sm: 13px;
  --text-caption: 12px;
  --text-label:   12px;
  --text-micro:   11px;

  /* ── Spacing ── */
  --space-1:  4px;
  --space-2:  8px;
  --space-3:  12px;
  --space-4:  16px;
  --space-5:  20px;
  --space-6:  24px;
  --space-7:  28px;
  --space-8:  32px;
  --space-9:  36px;
  --space-10: 40px;
  --space-11: 44px;
  --space-12: 48px;

  /* ── Shadows ── */
  --shadow-sm:    0 1px 2px rgba(0,0,0,0.05);
  --shadow-md:    0 1px 3px rgba(0,0,0,0.08), 0 1px 2px rgba(0,0,0,0.04);
  --shadow-lg:    0 4px 16px rgba(0,0,0,0.08), 0 2px 6px rgba(0,0,0,0.04);
  --shadow-xl:    0 8px 32px rgba(0,0,0,0.10), 0 4px 12px rgba(0,0,0,0.06);
  --shadow-brand: 0 4px 16px rgba(36,158,94,0.25);

  /* ── Border Radius ── */
  --radius-sm:   4px;
  --radius-md:   6px;
  --radius-lg:   12px;
  --radius-xl:   16px;
  --radius-2xl:  24px;
  --radius-full: 9999px;

  /* ── Z-Index Scale ── */
  --z-dropdown: 1000;
  --z-sticky: 1020;
  --z-fixed: 1030;
  --z-modal-backdrop: 1040;
  --z-modal: 1050;
  --z-popover: 1060;
  --z-tooltip: 1070;
  --z-toast: 1080;

  /* ── Animation Durations ── */
  --animation-duration-fast: 150ms;
  --animation-duration-normal: 300ms;
  --animation-duration-slow: 500ms;
  --animation-duration-slower: 700ms;

  /* ── Letter Spacing ── */
  --letter-spacing-tight: -0.025em;
  --letter-spacing-normal: 0em;
  --letter-spacing-wide: 0.025em;
  --letter-spacing-wider: 0.05em;
  --letter-spacing-widest: 0.1em;
}
```

---

## Quick Reference Table

### Button Variants Summary

| Variant   | Background  | Text       | Border                    | Hover bg    |
|-----------|-------------|------------|---------------------------|-------------|
| Primary   | `#249E5E`   | `#FFFFFF`  | none                      | `#1E8A51`   |
| Secondary | transparent | `#249E5E`  | `1.5px solid #249E5E`     | `#E8F7F8`   |
| Neutral   | `#FFFFFF`   | `#374151`  | `1px solid #E5E7EB`        | `#F9FAFB`   |
| Ghost     | transparent | `#374151`  | none                      | `#F3F4F6`   |
| Danger    | `#DC2626`   | `#FFFFFF`  | none                      | `#B91C1C`   |
| Success   | Gradient    | `#FFFFFF`  | none                      | Opacity 0.95 |
| Warning   | Gradient    | `#FFFFFF`  | none                      | Opacity 0.95 |
| Info      | Gradient    | `#FFFFFF`  | none                      | Opacity 0.95 |
| Link      | transparent | `#249E5E`  | none                      | underline   |

---

## Design Principles

1. **Consistency:** Use design tokens (CSS variables) for all colors, spacing, and typography
2. **Accessibility:** Maintain sufficient color contrast ratios (WCAG AA minimum)
3. **Hierarchy:** Use typography scale and color to establish visual hierarchy
4. **Spacing:** Follow 4px base unit for all spacing measurements
5. **Interactions:** Provide clear hover, active, and focus states for all interactive elements
6. **Brand Identity:** Primary green (`#249E5E`) is the main brand color used for primary actions and accents

---

## Usage Notes

- **Primary buttons** should be used sparingly - only for the main action on a page
- **Secondary buttons** are for important but not primary actions
- **Neutral buttons** are for canceling or less important actions
- **Ghost buttons** are for low-priority actions that don't need emphasis
- **Danger buttons** should be used only for destructive actions
- Always provide focus states for keyboard navigation accessibility
- Use consistent spacing tokens throughout the application
- Maintain consistent border radius for similar component types

---

*Last Updated: Based on Tag Governance project design system*

