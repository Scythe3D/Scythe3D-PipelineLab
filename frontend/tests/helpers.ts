import { expect, type Page } from '@playwright/test';

export async function enterDemoWorkspace(page: Page) {
  await page.goto('/');
  await page.getByRole('button', { name: 'Try the demo workspace' }).click();
  await expect(page.getByRole('link', { name: 'Pipelines' })).toBeVisible();
}
