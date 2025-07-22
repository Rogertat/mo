"use client";
import { cn } from "@/lib/utils";

export const BentoGrid = ({
  className,
  children,
  cols = { base: 1, md: 2, lg: 3, xl: 4 },
}: {
  className?: string;
  children: React.ReactNode;
  cols?: { base?: number; md?: number; lg?: number; xl?: number };
}) => {
  // Responsive grid columns
  const gridCols = [
    `grid-cols-${cols.base ?? 1}`,
    cols.md ? `md:grid-cols-${cols.md}` : '',
    cols.lg ? `lg:grid-cols-${cols.lg}` : '',
    cols.xl ? `xl:grid-cols-${cols.xl}` : '',
  ].join(' ');
  return (
    <div
      className={cn(
        `grid ${gridCols} gap-6 max-w-7xl mx-auto`,
        className
      )}
    >
      {children}
    </div>
  );
};

export const BentoGridItem = ({
  className,
  title,
  description,
  header,
  icon,
  children,
}: {
  className?: string;
  title?: string | React.ReactNode;
  description?: string | React.ReactNode;
  header?: React.ReactNode;
  icon?: React.ReactNode;
  children?: React.ReactNode;
}) => {
  return (
    <div
      className={cn(
        // Flat card style with border, shadow only on hover
        "row-span-1 rounded-2xl group/bento bg-card border border-neutral-200 dark:bg-black dark:border-white/10 shadow-none transition-all duration-200 hover:shadow-lg hover:-translate-y-1 flex flex-col p-6",
        className
      )}
    >
      {(header || icon) && (
        <div className="flex items-center gap-2 mb-2">
          {icon && <span className="text-2xl text-primary flex-shrink-0">{icon}</span>}
          {header && <div className="flex-1">{header}</div>}
        </div>
      )}
      {title && (
        <div className="font-bold text-lg text-neutral-700 dark:text-neutral-100 mb-1">
          {title}
        </div>
      )}
      {description && (
        <div className="font-normal text-neutral-500 text-sm dark:text-neutral-300 mb-2">
          {description}
        </div>
      )}
      <div className="flex-1 flex flex-col gap-2">{children}</div>
    </div>
  );
}; 