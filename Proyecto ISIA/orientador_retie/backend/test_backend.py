"""
============================================================================
Script de Verificación Rápida del Backend
============================================================================
Uso: python test_backend.py
============================================================================
"""

import requests

BASE_URL = "http://localhost:8000"


def test_health_check() -> bool:
    """Test del endpoint /health"""
    print("\n📋 Testing /health endpoint...")
    try:
        response = requests.get(f"{BASE_URL}/health", timeout=5)
        if response.status_code == 200:
            data = response.json()
            print(f"  ✅ Status: {data['status']}")
            print(f"  ✅ Version: {data['version']}")
            return True
        else:
            print(f"  ❌ Status Code: {response.status_code}")
            return False
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


def test_root_endpoint() -> bool:
    """Test del endpoint raíz /"""
    print("\n📋 Testing / root endpoint...")
    try:
        response = requests.get(BASE_URL, timeout=5)
        if response.status_code == 200:
            data = response.json()
            print(f"  ✅ Message: {data['message']}")
            print(f"  ✅ Docs: {data['docs']}")
            return True
        else:
            print(f"  ❌ Status Code: {response.status_code}")
            return False
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


def test_analyze_endpoint() -> bool:
    """Test del endpoint POST /api/v1/analyze"""
    print("\n📋 Testing POST /api/v1/analyze endpoint...")
    try:
        payload = {
            "description": (
                "Panel eléctrico residencial con múltiples breakers " "sin protección diferencial"
            ),
            "image_name": "panel_test.jpg",
            "user_context": "Vivienda unifamiliar en Bogotá",
        }

        response = requests.post(f"{BASE_URL}/api/v1/analyze", json=payload, timeout=10)

        if response.status_code == 200:
            data = response.json()
            print(f"  ✅ Analysis ID: {data['analysis_id']}")
            print(f"  ✅ Risk Level: {data['risk_level']}")
            print(f"  ✅ Article: {data['retie_article']['article_number']}")
            print(f"  ✅ Confidence: {data['confidence_score']}%")
            print(f"  ✅ Findings: {len(data.get('findings', []))} items")
            return True
        else:
            print(f"  ❌ Status Code: {response.status_code}")
            print(f"  ❌ Response: {response.text}")
            return False
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


def test_analyze_test_endpoint() -> bool:
    """Test del endpoint GET /api/v1/analyze/test"""
    print("\n📋 Testing GET /api/v1/analyze/test endpoint...")
    try:
        response = requests.get(f"{BASE_URL}/api/v1/analyze/test", timeout=5)
        if response.status_code == 200:
            data = response.json()
            print(f"  ✅ Status: {data['status']}")
            print(f"  ✅ Version: {data['version']}")
            return True
        else:
            print(f"  ❌ Status Code: {response.status_code}")
            return False
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


def test_swagger_docs() -> bool:
    """Verifica que la documentación Swagger esté disponible"""
    print("\n📋 Testing /docs (Swagger UI)...")
    try:
        response = requests.get(f"{BASE_URL}/docs", timeout=5)
        if response.status_code == 200:
            print("  ✅ Swagger UI disponible")
            return True
        else:
            print(f"  ❌ Status Code: {response.status_code}")
            return False
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


def main():
    """Ejecuta todos los tests"""
    print("=" * 70)
    print("🧪 ORIENTADOR RETIE - Test Suite del Backend")
    print("=" * 70)

    results = {
        "Health Check": test_health_check(),
        "Root Endpoint": test_root_endpoint(),
        "Swagger Docs": test_swagger_docs(),
        "Analyze Test Endpoint": test_analyze_test_endpoint(),
        "Analyze Endpoint (MOCK)": test_analyze_endpoint(),
    }

    print("\n" + "=" * 70)
    print("📊 RESUMEN DE PRUEBAS")
    print("=" * 70)

    passed = sum(1 for v in results.values() if v)
    total = len(results)

    for test_name, result in results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status} - {test_name}")

    print("=" * 70)
    print(f"Resultado: {passed}/{total} pruebas exitosas")

    if passed == total:
        print("🎉 ¡Todos los tests pasaron!")
        print("\n💡 Próximos pasos:")
        print("   1. Accede a http://localhost:8000/docs para ver la API completa")
        print("   2. Implementa la integración con ChromaDB (Desarrollador 2)")
        print("   3. Implementa la integración con OpenAI (Desarrollador 3)")
        return 0
    else:
        print("⚠️  Algunos tests fallaron. Verifica:")
        print("   1. Que el servidor esté corriendo: docker-compose up backend")
        print("   2. Que el puerto 8000 esté disponible")
        print("   3. Los logs del servidor: docker-compose logs backend")
        return 1


if __name__ == "__main__":
    exit(main())
