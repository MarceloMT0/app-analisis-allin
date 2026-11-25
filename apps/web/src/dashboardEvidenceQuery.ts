const destinationFilters = ['origin', 'query', 'code', 'work_order', 'unit'];

export function historicalEvidenceQuery(params: string, offset: number) {
  const request = new URLSearchParams(params);
  // Reference events describe the family/component rate, independently of the destination product.
  destinationFilters.forEach((key) => request.delete(key));
  request.set('evidence', 'true');
  request.set('offset', String(offset));
  return request.toString();
}
