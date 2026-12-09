import { api } from "./api";
import type { TokenResponse, User } from "../types/auth";

export function login(email: string, password: string): Promise<TokenResponse> {
  return api.post<TokenResponse>("/api/v1/auth/login", { email, password });
}

export function register(
  email: string,
  password: string,
  fullName: string,
): Promise<TokenResponse> {
  return api.post<TokenResponse>("/api/v1/auth/register", {
    email,
    password,
    full_name: fullName,
  });
}

export function fetchMe(): Promise<User> {
  return api.get<User>("/api/v1/auth/me");
}
