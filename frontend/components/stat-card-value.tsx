"use client"

interface StatCardValueProps {
  readonly isLoading: boolean
  readonly value: number | string
  readonly className?: string
}

export function StatCardValue({ isLoading, value, className = "" }: StatCardValueProps) {
  if (isLoading) {
    return <div className="h-7 w-12 animate-pulse rounded bg-muted" />
  }

  return <div className={className}>{value}</div>
}
