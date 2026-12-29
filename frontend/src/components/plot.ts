/** A chart column with a rounded top and a square foot. */
export function column(x: number, y: number, width: number, height: number, round = true): string {
  const r = round ? Math.min(4, height, width / 2) : 0
  return `M${x} ${y + height}V${y + r}q0 ${-r} ${r} ${-r}h${width - 2 * r}q${r} 0 ${r} ${r}V${y + height}Z`
}
