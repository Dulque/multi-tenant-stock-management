export type UserRole = "ADMIN" | "MANAGER" | "STAFF";

export type MovementType =
  | "PURCHASE_IN"
  | "SALE_OUT"
  | "TRANSFER"
  | "ADJUSTMENT"
  | "RETURN";

export interface Tenant {
  id: string;
  name: string;
  slug: string;
  allow_negative_stock: boolean;
  is_active: boolean;
  created_at: string;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  tenant_id: string;
  created_at: string;
}

export interface AuthResponse {
  access: string;
  refresh: string;
  user: User;
  tenant: Tenant;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface Product {
  id: string;
  sku: string;
  name: string;
  category: string;
  unit_of_measure: string;
  cost_price: string;
  selling_price: string;
  reorder_level: string;
  barcode: string;
  is_active: boolean;
  total_stock: string;
  is_low_stock: boolean;
  created_at: string;
  updated_at: string;
}

export interface Warehouse {
  id: string;
  name: string;
  code: string;
  location: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface WarehouseStockItem {
  id: string;
  product_id: string;
  product_sku: string;
  product_name: string;
  unit_of_measure: string;
  quantity: string;
  average_cost: string;
  total_value: string;
  updated_at: string;
}

export interface Supplier {
  id: string;
  name: string;
  contact_name: string;
  email: string;
  phone: string;
  address: string;
  is_active: boolean;
  created_at: string;
}

export interface StockMovement {
  id: string;
  movement_type: MovementType;
  product: string;
  product_sku: string;
  product_name: string;
  from_warehouse: string | null;
  from_warehouse_name: string | null;
  to_warehouse: string | null;
  to_warehouse_name: string | null;
  supplier: string | null;
  supplier_name: string | null;
  quantity: string;
  unit_cost: string | null;
  reference_number: string;
  note: string;
  created_by: string;
  created_by_email: string;
  timestamp: string;
  created_at: string;
}

export interface InviteToken {
  id: string;
  email: string;
  role: UserRole;
  token: string;
  invited_by_email: string;
  expires_at: string;
  accepted_at: string | null;
  is_valid: boolean;
  invite_link?: string;
  created_at: string;
}

export interface DashboardSummary {
  total_skus: number;
  warehouse_count: number;
  low_stock_count: number;
  total_stock_value: string | null;
  recent_movements: StockMovement[];
}

export interface LowStockItem {
  product_id: string;
  sku: string;
  name: string;
  category: string;
  unit_of_measure: string;
  total_stock: string;
  reorder_level: string;
  deficit: string;
}

export interface ValuationItem {
  product_id: string;
  sku: string;
  name: string;
  category: string;
  total_quantity: string;
  weighted_average_cost: string;
  total_value: string;
  warehouses: {
    warehouse_id: string;
    warehouse_code: string;
    warehouse_name: string;
    quantity: string;
    average_cost: string;
    total_value: string;
  }[];
}

export interface WarehouseSummaryItem {
  warehouse_id: string;
  warehouse_code: string;
  warehouse_name: string;
  is_active: boolean;
  sku_count: number;
  total_units: string;
  total_value: string;
}

export interface AuditLog {
  id: string;
  actor: string | null;
  actor_email: string;
  actor_name: string;
  action: string;
  target_type: string;
  target_id: string;
  metadata: Record<string, unknown>;
  created_at: string;
}
