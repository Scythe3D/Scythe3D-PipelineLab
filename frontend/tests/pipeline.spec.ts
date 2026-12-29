import { expect, test } from '@playwright/test';
import { enterDemoWorkspace } from './helpers';

test('pipeline editor provides an accessible node list workflow', async ({ page }) => {
  await enterDemoWorkspace(page);
  await page.goto('/pipelines/new');

  const nodeList = page.getByRole('complementary', { name: 'Accessible pipeline node list' });
  await expect(nodeList).toBeVisible();
  await expect(page.getByRole('button', { name: 'Create pipeline' })).toBeVisible();

  await page.getByRole('button', { name: 'Dataset', exact: true }).click();
  await page.getByRole('button', { name: 'Select Columns', exact: true }).click();

  await expect(page.locator('.node-row-main').filter({ hasText: 'Dataset' })).toBeVisible();
  await expect(page.locator('.node-row-main').filter({ hasText: 'Select Columns' })).toBeVisible();

  const connectForm = nodeList.locator('.connect-form');
  await connectForm.locator('select').nth(0).selectOption({ label: 'Dataset' });
  await connectForm.locator('select').nth(1).selectOption({ label: 'Select Columns' });
  await page.getByRole('button', { name: 'Add connection' }).click();

  await page.locator('.node-row-main').filter({ hasText: 'Select Columns' }).first().click();
  await expect(page.getByLabel('Label')).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'Columns', exact: true })).toBeVisible();
});
