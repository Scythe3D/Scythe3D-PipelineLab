import { expect, test } from '@playwright/test';
import { enterDemoWorkspace } from './helpers';

test('landing page and dataset import flow', async ({ page }) => {
  await enterDemoWorkspace(page);
  await expect(page.getByRole('heading', { name: /Build data pipelines/ })).toBeVisible();
  await expect(page.getByText('Backend status')).toBeVisible();

  await page.goto('/datasets');
  await expect(page.getByRole('heading', { name: 'Datasets', exact: true })).toBeVisible();
  await page.getByLabel('Dataset file').setInputFiles('tests/fixtures/people.csv');
  await page.getByRole('button', { name: 'Import dataset' }).click();

  await expect(page.getByRole('heading', { name: 'people.csv' })).toBeVisible();
  await expect(page.getByText('Sample rows')).toBeVisible();
  await expect(page.getByRole('cell', { name: 'Alice' })).toBeVisible();
});
