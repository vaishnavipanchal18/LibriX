#include <iostream>

int main(){


    int a=5;
    int b=10;
    b=a+b;
    a=b-a;
    b=b-a;
    std::cout << "a: " << a << ", b: " << b << std::endl;
    return 0;
}