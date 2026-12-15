import { expect, test, type Page } from '@playwright/test'

const E2E_USERNAME = process.env.ADMIN_USERNAME || 'admin'
const E2E_PASSWORD = process.env.ADMIN_PASSWORD || 'e2e-test-password'

async function authenticatePage(page: Page) {
  const resp = await page.request.post('/api/auth/login', {
    data: { username: E2E_USERNAME, password: E2E_PASSWORD },
  })
  expect(resp.ok(), `E2E login failed with HTTP ${resp.status()}`).toBeTruthy()
  const { access_token } = (await resp.json()) as { access_token: string }
  await page.addInitScript((token: string) => {
    localStorage.setItem('ka_jwt', token)
  }, access_token)
}

async function waitForHomeReady(page: Page) {
  const workspaceTitle = page.locator('.workspace-nav-title')
  const onboarding = page.locator('.empty-onboarding')
  await expect(workspaceTitle.or(onboarding)).toBeVisible()
}

test.describe('Knowledge Agent — Smoke Tests', () => {
  test('unauthenticated visit redirects to login and signs in', async ({ page }) => {
    await page.goto('/')
    await expect(page).toHaveURL(/\/login/)
    await expect(page.locator('.login-card')).toBeVisible()

    await page.locator('.login-card input[type="text"]').fill(E2E_USERNAME)
    await page.locator('.login-card input[type="password"]').fill(E2E_PASSWORD)
    await page.locator('.login-card .ant-btn-primary').click()

    await expect(page).not.toHaveURL(/\/login/)
    await waitForHomeReady(page)
  })

  test('landing page opens workspace or empty onboarding', async ({ page }) => {
    await authenticatePage(page)
    await page.goto('/')
    // 有知识库时自动进入工作区，无知识库时展示极简空态引导
    await waitForHomeReady(page)
  })

  test('create knowledge base', async ({ page }) => {
    await authenticatePage(page)
    await page.goto('/')
    await waitForHomeReady(page)

    // 点击侧栏 + 按钮打开创建弹窗
    await page.locator('.section-line-actions .ant-btn').first().click()
    await expect(page.locator('.ant-modal')).toBeVisible()

    // 填写名称并创建
    const name = `E2E-${Date.now()}`
    await page.locator('.ant-modal input[placeholder="知识库名称"]').fill(name)
    await page.locator('.ant-modal .ant-btn-primary').click()

    // 等待跳转到对话页
    await expect(page.locator('.workspace-nav-title')).toHaveText('对话')
    // 确认侧栏出现刚创建的知识库
    await expect(page.locator('.kb-item.active')).toBeVisible()
  })

  test('workspace shows conversation tab by default', async ({ page }) => {
    await authenticatePage(page)
    await page.goto('/')
    await waitForHomeReady(page)

    const kbItem = page.locator('.kb-item').first()
    if ((await kbItem.count()) === 0) {
      test.skip(true, 'No knowledge base available')
      return
    }
    await kbItem.click()
    await expect(page.locator('.workspace-nav-title')).toHaveText('对话')

    // 默认显示对话 tab
    await expect(page.locator('.ant-tabs-tab-active')).toContainText('对话')
    // 对话输入框可见
    await expect(page.locator('.conv-input-row textarea')).toBeVisible()
  })

  test('switch to conversation history tab', async ({ page }) => {
    await authenticatePage(page)
    await page.goto('/')
    await waitForHomeReady(page)

    const kbItem = page.locator('.kb-item').first()
    if ((await kbItem.count()) === 0) {
      test.skip(true, 'No knowledge base available')
      return
    }
    await kbItem.click()

    // 切换到对话记录 tab
    await page.locator('.ant-tabs-tab').filter({ hasText: '对话记录' }).click()
    await expect(page.locator('.history-block')).toBeVisible()
  })

  test('enter does not insert newline and shift-enter does', async ({ page }) => {
    await authenticatePage(page)
    await page.goto('/')
    await waitForHomeReady(page)

    await page.locator('.section-line-actions .ant-btn').first().click()
    await page.locator('.ant-modal input[placeholder="知识库名称"]').fill(`Keyboard-${Date.now()}`)
    await page.locator('.ant-modal .ant-btn-primary').click()

    const textarea = page.locator('.conv-input-row textarea')
    await expect(textarea).toBeVisible()
    await textarea.fill('hello')
    await textarea.press('Enter')
    await expect(textarea).toHaveValue('hello')

    await textarea.press('Shift+Enter')
    await expect(textarea).toHaveValue('hello\n')
  })

  test('navigate to documents page', async ({ page }) => {
    await authenticatePage(page)
    await page.goto('/')
    await waitForHomeReady(page)

    const kbItem = page.locator('.kb-item').first()
    if ((await kbItem.count()) === 0) {
      test.skip(true, 'No knowledge base available')
      return
    }
    await kbItem.click()

    // 点击顶栏「文档」按钮
    await page.locator('.workspace-nav-right button').click()
    await expect(page).toHaveURL(/\/documents$/)
    await expect(page.locator('.document-toolbar')).toBeVisible()
    await expect(page.locator('.workspace-nav-title')).toContainText('文档')
  })

  test('mobile sidebar toggle', async ({ page }) => {
    await authenticatePage(page)
    // 模拟平板宽度
    await page.setViewportSize({ width: 768, height: 1024 })
    await page.goto('/')
    await waitForHomeReady(page)

    // 汉堡按钮可见
    const toggle = page.locator('.sidebar-toggle')
    await expect(toggle).toBeVisible()

    // 侧栏初始隐藏
    const sidebar = page.locator('.sidebar')
    await expect(sidebar).not.toHaveClass(/open/)

    // 点击打开侧栏
    await toggle.click()
    await expect(sidebar).toHaveClass(/open/)

    // 点击遮罩关闭
    await page.locator('.sidebar-overlay').click()
    await expect(sidebar).not.toHaveClass(/open/)
  })
})
