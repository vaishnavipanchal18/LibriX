#include <iostream>
using namespace std;
int main() {
    int n = 5;

    int sum = 1; // Declare sum outside the loop
    for (int i = n; i >= 1; i--) {
        sum = sum * i;
        
    }

    cout << "Factorial of " << n << " is: " << sum << endl;
} 