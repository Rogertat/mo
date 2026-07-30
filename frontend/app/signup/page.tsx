"use client";

import { useEffect } from "react";
import { useNavigate } from "react-router-dom";

export default function SignupPage() {
  const navigate = useNavigate();

  useEffect(() => {
    navigate("/onboarding?step=2", { replace: true });
  }, [navigate]);

  return null;
}
