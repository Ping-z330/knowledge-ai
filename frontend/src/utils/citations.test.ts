import { describe, expect, it } from 'vitest'
import { extractCitedIds, highlightText, renderAnswerWithCitations } from './citations'

describe('citations security and rendering', () => {
  it('escapes HTML and script tags while preserving citation links', () => {
    const html = renderAnswerWithCitations(
      '结果如下 <script>alert(1)</script> 和 <img src=x onerror="steal()">[1]',
    )
    expect(html).not.toContain('<script>')
    expect(html).not.toContain('<img')
    expect(html).toContain('&lt;script&gt;alert(1)&lt;/script&gt;')
    expect(html).toContain('&lt;img src=x onerror=&quot;steal()&quot;&gt;')
    expect(html).toContain('<sup><a href="#" class="citation-link" data-citation="1">[1]</a></sup>')
  })

  it('escapes quotes and ampersands in plain answers', () => {
    const html = renderAnswerWithCitations(`A & B "quoted" 'single'[2]`)
    expect(html).toContain('A &amp; B &quot;quoted&quot; &#39;single&#39;')
    expect(html).toContain('data-citation="2"')
  })

  it('extracts unique cited ids', () => {
    expect(Array.from(extractCitedIds('见 [1]、[3] 以及 [1]'))).toEqual([1, 3])
  })

  it('highlightText escapes HTML before inserting mark tags', () => {
    const html = highlightText('<b>hello</b> world', 'hello')
    expect(html).not.toContain('<b>')
    expect(html).toContain('&lt;b&gt;<mark>hello</mark>&lt;/b&gt; world')
  })
})
