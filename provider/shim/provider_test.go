package shim

import (
	"runtime/debug"
	"testing"
)

func TestUpstreamVersionFromBuildInfo(t *testing.T) {
	t.Parallel()

	tests := []struct {
		name string
		info *debug.BuildInfo
		want string
	}{
		{
			name: "nil build info",
			info: nil,
			want: devUpstreamVersion,
		},
		{
			name: "missing dependency",
			info: &debug.BuildInfo{
				Deps: []*debug.Module{{Path: "example.com/other", Version: "v1.2.3"}},
			},
			want: devUpstreamVersion,
		},
		{
			name: "semver module version",
			info: &debug.BuildInfo{
				Deps: []*debug.Module{{Path: upstreamModulePath, Version: "v0.4.0"}},
			},
			want: "0.4.0",
		},
		{
			name: "replaced module version",
			info: &debug.BuildInfo{
				Deps: []*debug.Module{{
					Path:    upstreamModulePath,
					Version: "v0.3.5",
					Replace: &debug.Module{Path: upstreamModulePath, Version: "v0.4.1-rc.1"},
				}},
			},
			want: "0.4.1-rc.1",
		},
		{
			name: "devel placeholder",
			info: &debug.BuildInfo{
				Deps: []*debug.Module{{Path: upstreamModulePath, Version: "(devel)"}},
			},
			want: devUpstreamVersion,
		},
	}

	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			t.Parallel()
			if got := upstreamVersionFromBuildInfo(tc.info); got != tc.want {
				t.Fatalf("upstreamVersionFromBuildInfo() = %q, want %q", got, tc.want)
			}
		})
	}
}

func TestUserAgent(t *testing.T) {
	t.Parallel()
	if upstreamProviderVersion == "" || upstreamProviderVersion == devUpstreamVersion {
		t.Fatalf("expected compiled upstreamProviderVersion from go.mod, got %q", upstreamProviderVersion)
	}
	if got, want := userAgent("0.4.0", "0.4.0"), "pulumi-logfire/0.4.0 terraform-provider-logfire/0.4.0"; got != want {
		t.Fatalf("userAgent(0.4.0, 0.4.0) = %q, want %q", got, want)
	}
	if got, want := userAgent("", "0.4.0"), "terraform-provider-logfire/0.4.0"; got != want {
		t.Fatalf("userAgent(\"\", 0.4.0) = %q, want %q", got, want)
	}
	if New("0.4.0")() == nil {
		t.Fatal("New returned nil provider")
	}
}
