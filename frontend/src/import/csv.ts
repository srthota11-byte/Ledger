export function parseCsvHeaders(text: string): string[] {
  const source = text.startsWith('\uFEFF') ? text.slice(1) : text
  const fields: string[] = []
  let field = ''
  let quoted = false

  for (let index = 0; index < source.length; index += 1) {
    const character = source[index]
    if (character === '"') {
      if (quoted && source[index + 1] === '"') {
        field += '"'
        index += 1
      } else {
        quoted = !quoted
      }
      continue
    }
    if (character === ',' && !quoted) {
      fields.push(field)
      field = ''
      continue
    }
    if ((character === '\n' || character === '\r') && !quoted) {
      break
    }
    field += character
  }

  if (quoted) throw new Error('The CSV header contains an unclosed quote.')
  fields.push(field)
  return fields
}

export function findHeader(headers: string[], candidates: string[]) {
  return headers.find(header => {
    const normalized = header.trim().toLowerCase()
    return candidates.some(candidate => normalized.includes(candidate))
  }) ?? ''
}
