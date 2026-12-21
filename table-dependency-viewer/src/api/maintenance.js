import { apiClient } from './client.js';
export const supportApi = {
  tables: () => apiClient.get('/api/support/tables'),
  rows: (id, params) => apiClient.get(`/api/support/tables/${encodeURIComponent(id)}`, { params }),
  history: (id) => apiClient.get(`/api/support/tables/${encodeURIComponent(id)}/history`),
  backup: (id) => apiClient.get(`/api/support/tables/${encodeURIComponent(id)}/backup`),
  restore: (id, body) => apiClient.post(`/api/support/tables/${encodeURIComponent(id)}/restore`, body),
  preview: (id, body) => apiClient.post(`/api/support/tables/${encodeURIComponent(id)}/preview`, body),
  apply: (id, body) => apiClient.post(`/api/support/tables/${encodeURIComponent(id)}/apply`, body),
};
export const keyChangeApi = {
  tables: (params) => apiClient.get('/api/key-changes/tables', { params }),
  inspect: (params) => apiClient.get('/api/key-changes/table', { params }),
  preview: (body) => apiClient.post('/api/key-changes/preview', body),
  apply: (operation_id) => apiClient.post('/api/key-changes/apply', { operation_id }),
  status: (id) => apiClient.get(`/api/key-changes/requests/${encodeURIComponent(id)}`),
};

// getRandomValues is available on the internal HTTP deployment too.
export function supportOperationId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = [...bytes].map(value => value.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`;
}

export const objectGrantsApi = {
  current: object => apiClient.get('/api/object-grants/current',{params:object}),
  objects: search => apiClient.get('/api/object-grants/objects',{params:{search}}),
  roles: search => apiClient.get('/api/object-grants/roles',{params:{search}}),
  preview: body => apiClient.post('/api/object-grants/preview',body),
  apply: operation_id => apiClient.post('/api/object-grants/apply',{operation_id}),
  status: id => apiClient.get(`/api/object-grants/requests/${encodeURIComponent(id)}`),
  deliver: operation_id => apiClient.post('/api/object-grants/deliver',{operation_id}),
};
