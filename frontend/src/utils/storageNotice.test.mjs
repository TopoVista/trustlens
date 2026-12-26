import test from 'node:test';
import assert from 'node:assert/strict';
import { storageNotice } from './storageNotice.js';

test('managed retention wording is conditional on confirmed Postgres backend', () => {
  assert.match(storageNotice({storage_backend:'postgres',durable:true}), /Managed Postgres/);
  assert.match(storageNotice({storage_backend:'postgres',durable:true}), /Free-tier availability and retention remain limited/);
  for (const input of [null, {}, {storage_backend:'sqlite',durable:false}, {storage_backend:'sqlite',durable:true}, {storage_backend:'postgres',durable:false}]) {
    assert.match(storageNotice(input), /restart may remove stored sources/);
  }
});
