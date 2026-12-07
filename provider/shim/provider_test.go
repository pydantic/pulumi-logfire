package shim

import "testing"

func TestUserAgent(t *testing.T) {
	t.Parallel()
	if got, want := userAgent("0.4.0"), "pulumi-logfire/0.4.0 terraform-provider-logfire/0.4.0"; got != want {
		t.Fatalf("userAgent(0.4.0) = %q, want %q", got, want)
	}
	if got, want := userAgent(""), "terraform-provider-logfire/0.4.0"; got != want {
		t.Fatalf("userAgent(\"\") = %q, want %q", got, want)
	}
	if New("0.4.0")() == nil {
		t.Fatal("New returned nil provider")
	}
}
