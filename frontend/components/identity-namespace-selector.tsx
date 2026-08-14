"use client";

import { useCallback, useId, useMemo, useState } from "react";
import { ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { cn } from "@/lib/utils";
import {
  type IdentityNamespaceGroupKey,
  IDENTITY_NAMESPACE_DATA,
} from "@/lib/constants/identity-namespaces";

export type IdentityNamespaceSelection = {
  group: IdentityNamespaceGroupKey;
  code: string;
  name: string;
  primary: boolean;
  secondary: boolean;
};

function flagsKey(group: IdentityNamespaceGroupKey, code: string) {
  return `${group}::${code}`;
}

function selectionKey(s: IdentityNamespaceSelection) {
  return flagsKey(s.group, s.code);
}

type IdentityNamespaceSelectorProps = Readonly<{
  value?: IdentityNamespaceSelection[] | null;
  onChange?: (selection: IdentityNamespaceSelection[]) => void;
}>;

export function IdentityNamespaceSelector({
  value: controlledValue,
  onChange,
}: IdentityNamespaceSelectorProps) {
  const idPrimary = useId();
  const idSecondary = useId();
  const [open, setOpen] = useState(false);
  const [internalCommitted, setInternalCommitted] = useState<
    IdentityNamespaceSelection[]
  >([]);
  const committed =
    controlledValue !== undefined ? (controlledValue ?? []) : internalCommitted;

  const [draft, setDraft] = useState<IdentityNamespaceSelection[]>([]);

  const setCommitted = useCallback(
    (next: IdentityNamespaceSelection[]) => {
      if (onChange) onChange(next);
      if (controlledValue === undefined) setInternalCommitted(next);
    },
    [onChange, controlledValue]
  );

  const [activeGroup, setActiveGroup] =
    useState<IdentityNamespaceGroupKey>("standardNamespaces");
  const [activeCode, setActiveCode] = useState<string | null>(null);

  const groups = useMemo(
    () =>
      (Object.keys(IDENTITY_NAMESPACE_DATA) as IdentityNamespaceGroupKey[]).map(
        (key) => ({
          key,
          label: key,
          items: IDENTITY_NAMESPACE_DATA[key],
        })
      ),
    []
  );

  const activeEntry = useMemo(() => {
    if (!activeCode) return null;
    const list = IDENTITY_NAMESPACE_DATA[activeGroup];
    return list.find((e) => e.code === activeCode) ?? null;
  }, [activeGroup, activeCode]);

  const inDraft = useCallback(
    (group: IdentityNamespaceGroupKey, code: string) =>
      draft.some((d) => d.group === group && d.code === code),
    [draft]
  );

  const detailRow = useMemo(() => {
    if (!activeEntry) return null;
    return (
      draft.find((d) => d.group === activeGroup && d.code === activeEntry.code) ??
      null
    );
  }, [draft, activeGroup, activeEntry]);

  const detailFlags = detailRow
    ? { primary: detailRow.primary, secondary: detailRow.secondary }
    : { primary: false, secondary: false };

  const toggleRowInDraft = (
    group: IdentityNamespaceGroupKey,
    entry: { code: string; name: string }
  ) => {
    const k = flagsKey(group, entry.code);
    setDraft((prev) => {
      const exists = prev.find((d) => selectionKey(d) === k);
      if (exists) return prev.filter((d) => selectionKey(d) !== k);
      return [
        ...prev,
        {
          group,
          code: entry.code,
          name: entry.name,
          primary: false,
          secondary: false,
        },
      ];
    });
  };

  const setDetailPrimary = (checked: boolean) => {
    if (!activeCode || !activeEntry) return;
    const k = flagsKey(activeGroup, activeCode);
    setDraft((prev) => {
      let list = prev;
      if (!prev.some((d) => selectionKey(d) === k)) {
        list = [
          ...prev,
          {
            group: activeGroup,
            code: activeEntry.code,
            name: activeEntry.name,
            primary: false,
            secondary: false,
          },
        ];
      }
      return list.map((d) => {
        if (selectionKey(d) === k) return { ...d, primary: checked };
        if (checked) return { ...d, primary: false };
        return d;
      });
    });
  };

  const setDetailSecondary = (checked: boolean) => {
    if (!activeCode || !activeEntry) return;
    const k = flagsKey(activeGroup, activeCode);
    setDraft((prev) => {
      let list = prev;
      if (!prev.some((d) => selectionKey(d) === k)) {
        list = [
          ...prev,
          {
            group: activeGroup,
            code: activeEntry.code,
            name: activeEntry.name,
            primary: false,
            secondary: false,
          },
        ];
      }
      return list.map((d) =>
        selectionKey(d) === k ? { ...d, secondary: checked } : d
      );
    });
  };

  const applyDraft = () => {
    let primaries = 0;
    for (const d of draft) {
      if (d.primary) primaries += 1;
    }
    if (primaries > 1) {
      let seen = false;
      const normalized = draft.map((d) => {
        if (!d.primary) return d;
        if (!seen) {
          seen = true;
          return d;
        }
        return { ...d, primary: false };
      });
      console.warn(
        "[IdentityNamespaceSelector] normalized to single primary",
        normalized
      );
      setCommitted(normalized);
      console.log("[IdentityNamespaceSelector] selection applied", normalized);
      setOpen(false);
      return;
    }
    console.log("[IdentityNamespaceSelector] selection applied", draft);
    setCommitted(draft);
    setOpen(false);
  };

  let triggerLabel = "Select identity namespace(s)"
  if (committed.length === 1) {
    const primaryTag = committed[0].primary ? " [Primary]" : ""
    const secondaryTag = committed[0].secondary ? " [Secondary]" : ""
    triggerLabel = `${committed[0].name} (${committed[0].code})${primaryTag}${secondaryTag}`
  } else if (committed.length > 1) {
    const primaryNote = committed.some((c) => c.primary) ? " (1 primary)" : ""
    triggerLabel = `${committed.length} namespaces selected${primaryNote}`
  }

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (next) {
          setDraft(committed.map((c) => ({ ...c })));
          setActiveGroup(committed[0]?.group ?? "standardNamespaces");
          setActiveCode(committed[0]?.code ?? null);
        }
      }}
    >
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          role="combobox"
          aria-expanded={open}
          className="w-full max-w-md justify-between font-normal"
        >
          <span
            className={cn(
              committed.length === 0 && "text-muted-foreground",
              "truncate text-left"
            )}
          >
            {triggerLabel}
          </span>
          <ChevronRight className="ml-2 h-4 w-4 shrink-0 rotate-90 opacity-50" />
        </Button>
      </PopoverTrigger>
      <PopoverContent
        className="w-auto p-0 overflow-hidden"
        align="start"
        sideOffset={6}
      >
        <div className="flex flex-col">
          <div className="flex min-h-[280px] max-h-[360px] border-b rounded-t-md bg-popover shadow-md">
            <div className="flex w-[180px] flex-col border-r bg-background">
              {groups.map((g) => (
                <button
                  key={g.key}
                  type="button"
                  className={cn(
                    "flex items-center justify-between px-3 py-2 text-left text-sm hover:bg-accent",
                    activeGroup === g.key && "bg-accent"
                  )}
                  onMouseEnter={() => {
                    setActiveGroup(g.key);
                  }}
                  onClick={() => {
                    setActiveGroup(g.key);
                  }}
                >
                  <span className="truncate">{g.label}</span>
                  <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground" />
                </button>
              ))}
            </div>

            <ScrollArea className="h-[320px] w-[260px] border-r">
              <div className="p-1 space-y-0.5">
                {IDENTITY_NAMESPACE_DATA[activeGroup].map((entry) => {
                  const checked = inDraft(activeGroup, entry.code);
                  return (
                    <div
                      key={entry.code}
                      className={cn(
                        "flex items-start gap-1 rounded-sm",
                        activeCode === entry.code && "bg-accent"
                      )}
                    >
                      <div className="flex shrink-0 items-center pt-1.5 pl-1">
                        <Checkbox
                          checked={checked}
                          aria-label={`Include ${entry.name}`}
                          onClick={(e) => e.stopPropagation()}
                          onPointerDown={(e) => e.stopPropagation()}
                          onCheckedChange={() =>
                            toggleRowInDraft(activeGroup, entry)
                          }
                        />
                      </div>
                      <button
                        type="button"
                        className="flex min-w-0 flex-1 items-center justify-between px-1 py-1.5 text-left text-sm hover:bg-accent/50 rounded-sm"
                        onClick={() => setActiveCode(entry.code)}
                      >
                        <span className="line-clamp-2 pr-1">{entry.name}</span>
                        <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground" />
                      </button>
                    </div>
                  );
                })}
              </div>
            </ScrollArea>

            <div className="flex w-[220px] flex-col bg-background p-3 text-sm">
              {activeEntry ? (
                <>
                  <p className="font-semibold leading-tight">
                    {activeEntry.name}
                  </p>
                  <Separator className="my-2" />
                  <p className="text-muted-foreground">
                    Code:{" "}
                    <span className="font-mono text-foreground">
                      {activeEntry.code}
                    </span>
                  </p>
                  <Separator className="my-2" />
                  <p className="text-muted-foreground text-xs mb-2">
                    Use list checkboxes to include namespaces. Only one may be
                    Primary.
                  </p>
                  <div className="space-y-3">
                    <div className="flex items-center space-x-2">
                      <Checkbox
                        id={idPrimary}
                        checked={detailFlags.primary}
                        onCheckedChange={(c) => setDetailPrimary(c === true)}
                      />
                      <Label htmlFor={idPrimary} className="font-normal">
                        Primary (only one)
                      </Label>
                    </div>
                    <div className="flex items-center space-x-2">
                      <Checkbox
                        id={idSecondary}
                        checked={detailFlags.secondary}
                        onCheckedChange={(c) => setDetailSecondary(c === true)}
                      />
                      <Label htmlFor={idSecondary} className="font-normal">
                        Secondary
                      </Label>
                    </div>
                  </div>
                </>
              ) : (
                <p className="text-muted-foreground text-xs pt-2">
                  Select a namespace from the list.
                </p>
              )}
            </div>
          </div>
          <div className="flex justify-end gap-2 p-2 bg-muted/30 rounded-b-md">
            <Button type="button" size="sm" variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="button" size="sm" onClick={applyDraft}>
              Apply
            </Button>
          </div>
        </div>
      </PopoverContent>
    </Popover>
  );
}
