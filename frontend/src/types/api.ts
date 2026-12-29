export interface HealthResponse {
  status: string;
  app_name: string;
  app_version: string;
  database: string;
}

export interface AuthUser {
  id: string;
  username: string;
  is_guest: boolean;
}
