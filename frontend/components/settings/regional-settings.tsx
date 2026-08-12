"use client"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Button } from "@/components/ui/button"
import { useRegionalTime } from "@/context/regional-time-context"
import { toast } from "@/components/ui/use-toast"

export function RegionalSettings() {
  const {
    timezoneId,
    shortLabel,
    options,
    hasUserOverride,
    orgDefaultId,
    setTimezoneId,
    resetToOrgDefault,
    formatDateTime,
  } = useRegionalTime()

  const orgLabel =
    options.find((opt) => opt.id === orgDefaultId)?.shortLabel ?? orgDefaultId

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h3 className="text-2xl font-semibold tracking-tight">Regional</h3>
        <p className="text-sm text-muted-foreground">
          Choose how dates and times appear across audits, schedules, activity logs,
          and exports. Data is always stored in UTC on the server.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Display timezone</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-2 max-w-md">
            <Label htmlFor="display-timezone">Timezone</Label>
            <Select
              value={timezoneId}
              onValueChange={(value) => {
                setTimezoneId(value as typeof timezoneId)
                toast({
                  title: "Timezone updated",
                  description: `Times now display in ${value}.`,
                })
              }}
            >
              <SelectTrigger id="display-timezone" className="h-9">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {options.map((opt) => (
                  <SelectItem key={opt.id} value={opt.id}>
                    {opt.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <p className="text-sm text-muted-foreground">
            Preview: <span className="font-medium text-foreground">{formatDateTime(new Date())}</span>{" "}
            ({shortLabel})
          </p>

          <p className="text-xs text-muted-foreground">
            Organization default: {orgLabel}
            {hasUserOverride ? " — you have a personal override for this browser." : "."}
          </p>

          {hasUserOverride && orgDefaultId !== timezoneId ? (
            <Button type="button" variant="outline" size="sm" onClick={resetToOrgDefault}>
              Use organization default ({orgLabel})
            </Button>
          ) : null}
        </CardContent>
      </Card>
    </div>
  )
}
