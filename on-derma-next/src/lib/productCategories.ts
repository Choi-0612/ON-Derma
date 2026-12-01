export const productCategories = [['cream', '크림'], ['serum', '세럼·앰플'], ['toner', '토너'], ['lotion', '로션'], ['mist_oil', '미스트·오일'], ['set', '스킨케어 세트']] as const;
export type ProductCategory = (typeof productCategories)[number][0];
export function productCategoryLabel(value: string | null) {
  return productCategories.find(([key]) => key === value)?.[1] || '제품';
}
