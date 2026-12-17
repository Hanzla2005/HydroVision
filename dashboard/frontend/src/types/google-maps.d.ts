/* Ambient Google Maps JS API types used when VITE_GOOGLE_MAPS_API_KEY is supplied */
declare namespace google {
  namespace maps {
    enum MapTypeId {
      HYBRID = "hybrid",
      ROADMAP = "roadmap",
      SATELLITE = "satellite",
      TERRAIN = "terrain",
    }
    enum SymbolPath {
      CIRCLE = 0,
      FORWARD_CLOSED_ARROW = 1,
    }
    class Polyline {
      constructor(opts?: Record<string, any>);
      setMap(map: Map | null): void;
    }
    interface LatLngLiteral {
      lat: number;
      lng: number;
    }
    interface LatLng {
      lat(): number;
      lng(): number;
    }
    interface MapMouseEvent {
      latLng?: LatLng | null;
    }
    class LatLngBounds {
      constructor(sw?: LatLngLiteral, ne?: LatLngLiteral);
    }
    class Map {
      constructor(el: HTMLElement, opts?: Record<string, any>);
      setCenter(pos: LatLngLiteral): void;
      setZoom(zoom: number): void;
      setMapTypeId(type: MapTypeId | string): void;
      fitBounds(bounds: LatLngBounds, padding?: number): void;
      addListener(event: string, handler: (...args: any[]) => void): any;
    }
    class Marker {
      constructor(opts?: Record<string, any>);
      setMap(map: Map | null): void;
      addListener(event: string, handler: (...args: any[]) => void): any;
    }
    class GroundOverlay {
      constructor(url: string, bounds: Record<string, number>, opts?: Record<string, any>);
      setMap(map: Map | null): void;
      addListener(event: string, handler: (...args: any[]) => void): any;
    }
    namespace Data {
      interface Feature {
        getProperty(name: string): any;
      }
      interface MouseEvent {
        feature: Feature;
      }
    }
    class Data {
      constructor(opts?: Record<string, any>);
      addGeoJson(geoJson: Record<string, any>): any[];
      forEach(callback: (feature: Data.Feature) => void): void;
      remove(feature: Data.Feature): void;
      setStyle(style: (feature: Data.Feature) => Record<string, any>): void;
      addListener(event: string, handler: (event: Data.MouseEvent) => void): any;
    }
  }
}
